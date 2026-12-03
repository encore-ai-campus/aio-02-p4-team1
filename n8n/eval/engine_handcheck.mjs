// TOOL-102 order_engine 손 계산 대조 (D-13 16단계 · WBS 5.3.4 · 5.3.5) + 측정 도구 자기 검증 (G-A0)
//
// 정본 워크플로우 JSON(n8n/workflows/src/order_engine.json)에서 [F-008] ~ [F-012] Code 노드의 jsCode 를 그대로 꺼내
// n8n 밖(Node.js)에서 기능명세서(P-02) 손 계산 예시 · 갈래별 합성 입력으로 돌린다. n8n 이 떠 있지 않아도 된다.
//
//     node n8n/eval/engine_handcheck.mjs          # 결과: n8n/runs/dev/engine_handcheck_<ts>.json · 종료 코드 0 = 통과
//
// 자기 검증: 같은 사례를 '일부러 틀린 코드'(변이 4종)로도 돌려, 이 대조가 틀린 계산을 FAIL 로 잡는지 확인한다.
// 변이를 하나라도 통과시키면 대조 자체가 무딘 것이라 통과로 보지 않는다.
// F-005 ~ F-007 은 정책 DB · Odoo 실데이터 대조로 확인했다(D-10 TOOL-102 각 절). Q-03 에서 tests/n8n/ 이 이 스크립트를 부른다.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const wf = JSON.parse(readFileSync(path.join(ROOT, 'n8n/workflows/src/order_engine.json'), 'utf8'));
const codeOf = name => { const n = wf.nodes.find(x => x.name === name); if (!n) throw new Error(`노드 없음: ${name}`); return n.parameters.jsCode; };
const CODE = { f008: codeOf('[F-008] 시간대 패턴'), f009: codeOf('[F-009] 미래 재고'), f010: codeOf('[F-010] 손익표'), f011: codeOf('[F-011] 전략'), f012: codeOf('[F-012] 판정') };
const runner = code => input => new Function('$input', '$', '$execution', code)({ first: () => ({ json: input }) }, () => ({ first: () => ({ json: {} }) }), { id: 'local' })[0].json;
const near = (a, b, tol) => Math.abs(a - b) <= tol;
const D = n => new Date(Date.parse('2026-12-03T00:00:00Z') + n * 86400e3).toISOString().slice(0, 10);

function cases(C) {
  const out = [];
  const check = (id, desc, cond, got) => out.push({ id, desc, pass: !!cond, got });
  const f008 = runner(C.f008), f009 = runner(C.f009), f010 = runner(C.f010), f011 = runner(C.f011), f012 = runner(C.f012);

  // F-008 — 판정 3조건 · 카테고리 대체
  const P8 = (id, cat, hours, lines) => ({ product_id: id, pos_category_ids: [cat], sales: { hours, lines } });
  const r8 = f008({ status: 'ok', products: [
    P8(1, 10, { '08': 10, '12': 12, '15': 9, '18': 11, '21': 8 }, 40), P8(2, 10, { '12': 50 }, 40), P8(3, 10, { '12': 90, '08': 4, '15': 3, '18': 3 }, 40),
    P8(4, 10, { '08': 20, '12': 20, '18': 20 }, 40), P8(5, 20, { '09': 1, '13': 1 }, 2), P8(6, 20, { '10': 3, '14': 2, '19': 2, '22': 2 }, 30) ] }).products;
  const tp = i => r8[i].time_pattern;
  check('F008-1', '분산 5시각 → 적용(상품)', tp(0).applied && tp(0).source === 'product', tp(0).source);
  check('F008-2', '단일 · 최빈 0.9 · 3시각 → 미적용', !tp(1).applied && !tp(2).applied && !tp(3).applied, [tp(1).reason, tp(2).reason, tp(3).reason]);
  check('F008-3', '표본 2건 → 카테고리 비중 적용', tp(4).applied && tp(4).source === 'category', tp(4).source);

  // F-009 — 기능명세서 손 계산 예시(신선 Y)
  const Y = { product_id: 1, policy: { min_sellable_days: { value: 0 } }, stock: { available: 8 },
    expiry: { lots: [{ lot: 'A', qty: 3, reserved: 0, expiration_date: D(1) + ' 00:00:00' }, { lot: 'B', qty: 5, reserved: 0, expiration_date: D(3) + ' 00:00:00' }],
              product_rule: { use_expiration_date: true, expiration_days: 3 } },
    incoming: [{ order: 'P1', date_planned: D(1) + ' 09:00:00', qty_open: 6 }],
    forecast: { horizon: { lead_days: 2 }, lambda: [2, 5, 5, 4].map((l, i) => ({ date: D(i), lambda: l })) } };
  const r9 = f009({ status: 'ok', as_of: D(0) + 'T09:00:00', products: [Y, { ...Y, product_id: 2, policy: { min_sellable_days: { value: 2 } } }] }).products;
  const fs = r9[0].future_stock;
  const want9 = [[8, 0, 2, 1, 5, 0], [11, 6, 5, 0, 6, 0], [6, 0, 5, 0, 1, 0], [1, 0, 1, 0, 0, 3]];   // 시작 · 입고 · 판매 · 폐기 · 마감 · 미충족
  const got9 = fs.days.map(d => [d.start, d.incoming, d.sold, d.waste, d.end, d.unmet]);
  check('F009-1', '날짜별 표 4행 전 칸(시작 · 입고 · 판매 · 폐기 · 마감 · 미충족)', JSON.stringify(got9) === JSON.stringify(want9), got9);
  check('F009-2', '품절 D3 · 폐기 위험 1 · 도착일 시작 재고 6', fs.stockout && fs.stockout.date === D(3) && fs.waste_risk === 1 && fs.arrival.start_stock === 6,
        [fs.stockout_label, fs.waste_risk, fs.arrival.start_stock]);
  check('F009-3', '최소 잔여 2일 → A 3개 제외 · 품절 D2', r9[1].future_stock.short_life_excluded === 3 && r9[1].future_stock.stockout.date === D(2), r9[1].future_stock.stockout_label);

  // F-010 — 기능명세서 손 계산 예시(신선 X) · F-011 이어서
  const pol = (o = {}) => ({ min_order_qty: { value: 1 }, order_multiple: { value: 1 }, max_order_qty: { value: null }, holding_cost_rate: { value: 2 },
    waste_tolerance: { value: 5 }, target_fill_rate: { value: 95 }, default_strategy: { value: 'bal' }, ...o });
  const X = (id, extra = {}) => ({ product_id: id, sale_price: 1700, supplier: { unit_cost: 1100 }, logic: { leftover: 'waste' }, product_class: 'fresh', policy: pol(),
    forecast: { horizon: { lead_days: 2, sell_days: 1 }, lambda: [{ lambda: 9 }, { lambda: 9 }, { lambda: 3 }] }, future_stock: { arrival: { start_stock: 0, date: D(2) } }, ...extra });
  const r10 = f010({ status: 'ok', products: [X(1), X(2, { policy: pol({ min_order_qty: { value: 3 }, order_multiple: { value: 2 } }) })] }).products;
  const o = r10[0].optimization;
  const want10 = [[0, 0, 0, 3, 0, 0], [1, 0.95, 0.05, 2.05, 515, 1615], [2, 1.75, 0.25, 1.25, 777, 2977], [3, 2.33, 0.67, 0.67, 657, 3957], [4, 2.68, 1.32, 0.32, 157, 4557], [5, 2.87, 2.13, 0.13, -629, 4871]];
  const bad10 = want10.filter(([q, s, w, u, p, rv]) => { const c = o.candidates.find(x => x.q === q);
    return !c || !near(c.sales, s, 0.01) || !near(c.waste, w, 0.01) || !near(c.unmet, u, 0.01) || !near(c.profit, p, 2) || !near(c.revenue, rv, 2); });
  check('F010-1', '손익표 Q 0 ~ 5 전 칸(예상 판매 · 폐기 · 미충족 · 기대이익 · 매출)', bad10.length === 0, bad10.map(x => x[0]));
  check('F010-2', '최적 Q 2 · 임계 비율 0.353', o.best_q === 2 && o.critical_ratio === 0.353, [o.best_q, o.critical_ratio]);
  check('F010-3', '최소 3 · 단위 2 → 후보 0, 3, 5, 7 …', r10[1].optimization.candidates.slice(0, 4).map(c => c.q).join(',') === '0,3,5,7', r10[1].optimization.candidates.map(c => c.q));
  const r11 = f011({ status: 'ok', products: r10.slice(0, 1) });
  const s = r11.products[0].strategies;
  check('F011-1', '보수 1(4.98%) · 균형 2 · 공격 5(95.5%) · 순서 정상', s.cons.q === 1 && s.bal.q === 2 && s.aggr.q === 5 && s.order_ok && /4\.98/.test(s.cons.reason) && /95\.5/.test(s.aggr.reason),
        [s.cons.q, s.bal.q, s.aggr.q, s.cons.reason, s.aggr.reason]);

  // F-012 — 판정 갈래
  const okFlags = { stock: '있음', sales: '있음', supplier: '있음', unit_cost: '있음', expiry: '없음' };
  const st = q => ({ default: 'bal', default_name: '균형', default_q: q, order_ok: true, bal: { q, reason: '' } });
  const B = (id, x = {}) => ({ product_id: id, fresh: false, flags: okFlags, missing_required: [], exception: { kind: null }, product_class: 'general', stock: { available: 3 }, logic: {},
    optimization: { cost: 1000, reverse_margin: false }, strategies: st(2), ...x });
  const r12 = f012({ status: 'ok', products: [B(1), B(2, { fresh: true }), B(3, { strategies: st(0) }), B(4, { product_class: 'slow', logic: { stock_blocks_order: true } }),
    B(5, { flags: { ...okFlags, sales: '없음' }, missing_required: ['sales'], strategies: st(0) })] });
  const v = r12.products.map(p => `${p.verdict.verdict}:${p.verdict.reason_code}`);
  check('F012-1', '추천 · 신선 소비기한 없음 → 검토 · 발주량 0 · 저회전 재고 · 판매 없음(결측 아님)',
        v.join('|') === 'recommend:recommend|review:fresh_no_expiry|none:zero_qty|none:slow_in_stock|none:zero_qty' && r12.verdict_summary.recommend_amount === 2000, v);
  // 예외 정책 값을 따른다(/정책 으로 바꾼 값 — D-10 결정 28): 신상품 규칙 none → 발주 불필요 · 판매 중단 규칙 review → 검토 필요 · 저회전 규칙 review → 검토 필요
  const pv = o => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, { value: v }]));
  const r12b = f012({ status: 'ok', products: [
    B(11, { exception: { kind: 'new' }, strategies: null, optimization: null, policy: pv({ new_product_rule: 'none' }) }),
    B(12, { exception: { kind: 'new' }, strategies: null, optimization: null, policy: pv({ new_product_rule: 'review' }) }),
    B(13, { exception: { kind: 'discontinued' }, strategies: st(0), policy: pv({ discontinued_rule: 'review' }) }),
    B(14, { product_class: 'slow', logic: { stock_blocks_order: true }, policy: pv({ slow_mover_rule: 'review' }) }) ] });
  const v2 = r12b.products.map(p => `${p.verdict.verdict}:${p.verdict.reason_code}`);
  check('F012-2', '예외 정책 값 반영 — 신상품 none/review · 판매 중단 review · 저회전 review',
        v2.join('|') === 'none:exception_new|review:exception_new|review:discontinued|review:slow_in_stock', v2);
  return out;
}

// 변이 — 정본 코드에서 한 곳만 틀리게 바꾼다. 바꿀 문자열이 없으면(코드가 바뀌어 변이가 낡았으면) 그 자체를 실패로 본다
const MUTANTS = [
  { id: 'M1', desc: 'F-009 판매 순서를 긴 기한부터로', key: 'f009', from: 'sort((a, b) => a.last - b.last)', to: 'sort((a, b) => b.last - a.last)' },
  { id: 'M2', desc: 'F-010 기대 판매 꼬리 합을 한 칸 더', key: 'f010', from: 'for (let k = 0; k < n; k++) e += tail[k]', to: 'for (let k = 0; k <= n; k++) e += tail[k]' },
  { id: 'M3', desc: 'F-011 충족률 기준을 1%p 높게', key: 'f011', from: 'x.sales / o.lambda_sum >= fill - EPS', to: 'x.sales / o.lambda_sum >= fill + 0.01' },
  { id: 'M4', desc: 'F-012 신선 소비기한 없음 규칙 삭제', key: 'f012', from: "if (p.fresh && flags.expiry !== '있음')", to: 'if (false)' },
  { id: 'M5', desc: 'F-012 판매 중단 예외 정책 값 무시', key: 'f012', from: "(ruleOf('discontinued_rule') === 'review' ? review : none)", to: 'none' },
];

const base = cases(CODE);
const mutants = MUTANTS.map(m => {
  if (!CODE[m.key].includes(m.from)) return { ...m, caught: false, note: '변이 대상 문자열이 정본 코드에 없다 — 변이를 갱신할 것' };
  let failed;
  try { failed = cases({ ...CODE, [m.key]: CODE[m.key].replace(m.from, m.to) }).filter(c => !c.pass).map(c => c.id); }
  catch (e) { failed = [`예외: ${e.message}`]; }
  return { id: m.id, desc: m.desc, caught: failed.length > 0, failed };
});
const pass = base.every(c => c.pass) && mutants.every(m => m.caught);
const ts = new Date(Date.now() + 9 * 3600e3).toISOString().replace(/[-:]/g, '').replace('T', '_').slice(0, 13);
const result = { tool: 'engine_handcheck', at_kst: ts, source: 'n8n/workflows/src/order_engine.json', pass,
  cases: base, self_check: { mutants, all_caught: mutants.every(m => m.caught) } };
mkdirSync(path.join(ROOT, 'n8n/runs/dev'), { recursive: true });
const file = path.join(ROOT, `n8n/runs/dev/engine_handcheck_${ts}.json`);
writeFileSync(file, JSON.stringify(result, null, 2), 'utf8');
for (const c of base) console.log(`${c.pass ? 'PASS' : 'FAIL'}  ${c.id}  ${c.desc}`);
for (const m of mutants) console.log(`${m.caught ? 'CAUGHT' : 'MISSED'}  ${m.id}  ${m.desc}  → ${m.caught ? m.failed.join(', ') : m.note || '전부 통과(대조가 무디다)'}`);
console.log(`\n결과: ${pass ? '통과' : '실패'} — 사례 ${base.filter(c => c.pass).length}/${base.length} · 변이 검출 ${mutants.filter(m => m.caught).length}/${mutants.length}`);
console.log(path.relative(ROOT, file));
process.exit(pass ? 0 : 1);
