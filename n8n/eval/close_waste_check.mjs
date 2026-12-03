// TOOL-105 close_waste (F-023) 합성 시험 — 정본 n8n/workflows/src/tool_odoo_waste.json 의 코드 노드를 그대로 꺼내 Node 로 돌린다
// 실제 폐기 확정(Odoo 재고가 줄어드는 경로)은 dev 실측에서 일부러 돌리지 않았다(엔진 측정값이 바뀐다) — 그 경로를 여기서 잰다
// G-A0: 정상 케이스가 정상으로(사례 C1 ~ C8) + 알려진 결함이 결함으로(변이 M1 ~ M4) 판정되는지 함께 본다
// 사례의 판정은 넘겨받은 코드(code)로만 한다 — 첫 작성본의 C7 이 원본(SRC)을 읽어 변이 M1 을 놓쳤다(G-A0 변이 검출로 발견)
// 실행: node n8n/eval/close_waste_check.mjs   (종료 코드 0 = 전부 통과) · 결과 파일 n8n/runs/dev/close_waste_check_<ts>.json
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const wf = JSON.parse(readFileSync(join(ROOT, 'n8n/workflows/src/tool_odoo_waste.json'), 'utf8'));
const SRC = Object.fromEntries(wf.nodes.filter(n => n.type === 'n8n-nodes-base.code').map(n => [n.name, n.parameters.jsCode]));

// 노드 실행기 — ctx = { 노드 이름: json 또는 [json…] }. 없는 노드는 isExecuted=false
function run(code, ctx, input) {
  const $ = name => {
    const v = ctx[name]; const arr = v === undefined ? [] : Array.isArray(v) ? v : [v];
    return { isExecuted: v !== undefined, first: () => ({ json: arr[0] }), all: () => arr.map(json => ({ json })) };
  };
  const inp = input === undefined ? [] : Array.isArray(input) ? input : [input];
  const $input = { first: () => ({ json: inp[0] }), all: () => inp.map(json => ({ json })) };
  return new Function('$', '$input', '$execution', code)($, $input, { id: 'T' }).map(i => i.json);
}
const ok = body => ({ statusCode: 200, body: JSON.stringify(body) });
const http = (code, body) => ({ statusCode: code, body: JSON.stringify(body) });

// 공통 재료 — 상품 151 로트 5(7개 · 원가 1000) · 상품 152 로트 6(4개 · 원가 2100), CVS/재고(45), 회사 4, 폐기 위치 37
const QUANTS = [
  { id: 55, product_id: [151, '우유'], lot_id: [5, 'L5'], location_id: [45, 'CVS/재고'], company_id: [4, 'C'], quantity: 7, reserved_quantity: 0, expiration_date: '2026-12-02 03:12:37' },
  { id: 56, product_id: [152, '샌드위치'], lot_id: [6, 'L6'], location_id: [45, 'CVS/재고'], company_id: [4, 'C'], quantity: 4, reserved_quantity: 0, expiration_date: '2026-12-03 03:12:37' },
];
const PRODUCTS = [{ id: 151, display_name: '우유', standard_price: 1000 }, { id: 152, display_name: '샌드위치', standard_price: 2100 }];
const LOCS = [{ id: 35, name: 'Inventory adjustment', company_id: [4, 'C'] }, { id: 37, name: 'Scrap', company_id: [4, 'C'] }];
const mv = (id, pid, lot, state, origin = '편AI점 마감 2026-12-03', qty = 7) =>
  ({ id, state, origin, product_id: [pid, ''], lot_ids: [lot], location_id: [45, ''], quantity: qty, reference: state === 'done' ? `SP/${id}` : false });

function pipeline(code, { close_date = '2026-12-03', dry_run = false, quants = ok(QUANTS), moves = ok([]), prev_retry = [], create, scrap = [], reread }) {
  const ctx = {};
  ctx['마감 준비'] = run(code['마감 준비'], ctx, { close_date, dry_run })[0];
  ctx['마감 선점'] = { x: { claimed: true, before: { status: 'running' }, prev_retry } };
  ctx['기한 경과 재고'] = quants;
  ctx['조회 본문'] = run(code['조회 본문'], ctx, quants)[0];
  ctx['기존 폐기 확인'] = moves; ctx['상품 원가'] = ok(PRODUCTS); ctx['폐기 위치'] = ok(LOCS);
  const plan = ctx['폐기 계획'] = run(code['폐기 계획'], ctx)[0];
  const branch = !plan.ok || plan.dry_run ? 2 : plan.to_create.length ? 0 : plan.to_scrap_existing.length ? 1 : 2;
  if (branch !== 2) {
    // 생성은 항목마다 1번(생성 목록) — create 는 항목별 응답 배열, 하나만 주면 모든 항목에 같은 응답
    if (branch === 0) { const g = ctx['생성 목록'] = run(code['생성 목록'], ctx); ctx['폐기 초안 생성'] = Array.isArray(create) ? create : g.map(() => create); }
    const list = ctx['확정 목록'] = run(code['확정 목록'], ctx);
    const real = list.filter(j => !j.skip);
    // '폐기 확정'은 '확정 반복'(Loop Over Items) 안에서 1건씩 돈다 — 결과 정리는 반복 노드의 done 출력(확정 응답 전부)을 읽는다
    if (real.length) ctx['확정 반복'] = real.map((_, i) => scrap[i] ?? ok(true));
    ctx['폐기 다시 읽기'] = reread;
  }
  ctx['결과 정리'] = run(code['결과 정리'], ctx)[0];
  ctx['결과 기록'] = dry_run ? {} : { x: { status: ctx['결과 정리'].status } };
  return { plan, out: run(code['마감 결과'], ctx)[0] };
}

const CASES = [
  { id: 'C1', what: '전부 확정 → done · 상품별 수량 · 원가', a: { create: [ok([901]), ok([902])], reread: ok([mv(901, 151, 5, 'done'), mv(902, 152, 6, 'done', undefined, 4)]) },
    expect: r => r.out.status === 'done' && r.out.waste.total_qty === 11 && r.out.waste.total_cost === 15400 && r.out.retry_products.length === 0 && r.out.alert === null
                && r.plan.to_create[0].vals.location_dest_id === 37 && r.plan.to_create[0].vals.is_scrap === true && r.plan.to_create[0].vals.origin === '편AI점 마감 2026-12-03' },
  { id: 'C2', what: '하나는 재고 부족(안내 창) → partial · 재시도 1 · 알림', a: { create: [ok([901]), ok([902])], scrap: [ok(true), ok({ res_model: 'stock.warn.insufficient.qty.scrap', type: 'ir.actions.act_window' })],
      reread: ok([mv(901, 151, 5, 'done'), mv(902, 152, 6, 'assigned', undefined, 4)]) },
    expect: r => r.out.status === 'partial' && r.out.waste.total_qty === 7 && r.out.retry_products.length === 1 && r.out.retry_products[0].product_id === 152
                && /재고 부족/.test(r.out.retry_products[0].reason) && /일부 실패/.test(r.out.alert) },
  { id: 'C3', what: '같은 날 두 번째 실행 — 151 은 오늘 확정됨 · 152 는 초안 남음 → 151 건너뜀 · 152 초안 재사용(새로 안 만듦)',
    a: { moves: ok([mv(901, 151, 5, 'done'), mv(902, 152, 6, 'assigned', undefined, 4)]), reread: ok([mv(901, 151, 5, 'done'), mv(902, 152, 6, 'done', undefined, 4)]) },
    expect: r => r.plan.to_create.length === 0 && r.plan.to_scrap_existing.length === 1 && r.plan.to_scrap_existing[0].move_id === 902
                && r.plan.targets.find(t => t.product_id === 151).action === 'already_done' && r.out.status === 'done' && r.out.waste.total_qty === 11 },
  { id: 'C4', what: '초안 생성이 명확한 오류(400) → 확정 호출 없음 · failed · 재시도 2', a: { create: http(400, { name: 'odoo.exceptions.ValidationError', message: '필수 값' }), reread: ok([]) },
    expect: r => r.out.status === 'failed' && r.out.retry_products.length === 2 && r.out.retry_products.every(x => /초안 생성 실패/.test(x.reason)) && /실패/.test(r.out.alert) },
  { id: 'C5', what: '기한 경과 재고 조회 실패 → 0건으로 바꾸지 않고 failed · 전날 재시도 목록을 이어 받음',
    a: { quants: { error: { message: 'timeout' } }, prev_retry: [{ key: '151|5|45', product_id: 151, name: '우유', qty: 7 }] },
    expect: r => r.out.status === 'failed' && r.out.reasons.some(x => /조회 실패/.test(x)) && r.out.retry_products.length === 1 },
  { id: 'C6', what: 'dry_run → 쓰지 않음(생성 · 확정 노드 미실행) · 예정 11개 · 15,400원', a: { dry_run: true },
    expect: r => r.out.status === 'dry_run' && r.out.planned.qty === 11 && r.out.planned.cost === 15400 && r.out.retry_products.length === 0 },
  { id: 'C7', what: '경계: 마감일 12-03 → 소비기한(KST) 12-04 까지가 대상 = expiration_date < 2026-12-04 15:00:00 UTC (결정 17 · 31)', a: { dry_run: true },
    expect: (r, code) => { const p = run(code['마감 준비'], {}, { close_date: '2026-12-03' })[0]; return p.cutoff_utc === '2026-12-04 15:00:00' && p.req_quants.domain.some(d => d[0] === 'lot_id.expiration_date' && d[1] === '<' && d[2] === '2026-12-04 15:00:00'); } },
  { id: 'C8', what: '전날 재시도 목록 — 오늘도 대상이면 retry_today · 사라졌으면 not_found_today', a: { dry_run: true, prev_retry: [{ key: '151|5|45' }, { key: '999|1|45' }] },
    expect: r => r.out.prev_retry.find(x => x.key === '151|5|45').now === 'retry_today' && r.out.prev_retry.find(x => x.key === '999|1|45').now === 'not_found_today' },
  { id: 'C9', what: '생성은 상품별 1건씩 — 151 생성 · 확정 응답 정상인데 다시 읽으니 미확정 / 152 생성 오류 → 사유가 상품별로 갈린다',
    a: { create: [ok([901]), http(500, { name: 'builtins.ValueError', message: 'Expected singleton' })], scrap: [ok(true)], reread: ok([mv(901, 151, 5, 'assigned')]) },
    expect: r => r.out.status === 'failed' && r.out.retry_products.length === 2
                && /확정 안 됨\(state assigned\)/.test(r.out.retry_products.find(x => x.product_id === 151).reason)
                && /초안 생성 실패: Expected singleton/.test(r.out.retry_products.find(x => x.product_id === 152).reason) },
];

const MUTANTS = [
  { id: 'M1', what: '경계 하루 당김(소비기한 당일까지 판다로 착각)', node: '마감 준비', from: 'addDays(close_date, 2)', to: 'addDays(close_date, 1)' },
  { id: 'M2', what: '확정 하나만 있어도 done 으로 판정', node: '결과 정리', from: "retry.length === 0 ? 'done'", to: "lines.length ? 'done'" },
  { id: 'M3', what: '오늘 이미 확정된 것을 다시 만든다(중복 폐기)', node: '폐기 계획', from: "doneToday.has(k) ? 'already_done'", to: "false ? 'already_done'" },
  { id: 'M4', what: '안내 창(재고 부족) 응답을 성공으로 본다 → 사유 누락', node: '결과 정리', from: "pv.v.res_model === 'stock.warn.insufficient.qty.scrap'", to: 'false' },
  { id: 'M5', what: '생성 실패 하나를 새로 만든 상품 전부의 사유로 붙인다(상품별 구분 없음)', node: '결과 정리', from: "(listMeta.create_errors ? listMeta.create_errors[t.key] : listMeta.create_error) ?", to: 'listMeta.create_error ?' },
];

function evalAll(code) {
  return CASES.map(c => { let pass = false, err = null, r = null;
    try { r = pipeline(code, c.a); pass = !!c.expect(r, code); } catch (e) { err = String(e.message || e); }
    return { id: c.id, what: c.what, pass, err, status: r?.out?.status ?? null }; });
}
const base = evalAll(SRC);
const mutants = MUTANTS.map(m => {
  if (!SRC[m.node].includes(m.from)) return { ...m, caught: false, err: '변이 지점 없음(정본이 바뀌었다 — 변이를 고친다)' };
  const res = evalAll({ ...SRC, [m.node]: SRC[m.node].replace(m.from, m.to) });
  const failed = res.filter(x => !x.pass).map(x => x.id);
  return { id: m.id, what: m.what, caught: failed.length > 0, failed_cases: failed };
});
for (const c of base) console.log(`${c.pass ? 'PASS' : 'FAIL'} ${c.id} ${c.what}${c.err ? ' — ' + c.err : ''}`);
for (const m of mutants) console.log(`${m.caught ? 'CAUGHT' : 'MISSED'} ${m.id} ${m.what} ${m.failed_cases ? '→ ' + m.failed_cases.join(',') : m.err}`);
const allOk = base.every(c => c.pass) && mutants.every(m => m.caught);
const ts = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 16).replace(/[-:]/g, '').replace('T', '_');
mkdirSync(join(ROOT, 'n8n/runs/dev'), { recursive: true });
const f = join(ROOT, `n8n/runs/dev/close_waste_check_${ts}.json`);
writeFileSync(f, JSON.stringify({ tool: 'close_waste', source: 'n8n/workflows/src/tool_odoo_waste.json', cases: base, mutants, ok: allOk }, null, 2) + '\n');
console.log(`${base.filter(c => c.pass).length}/${base.length} 사례 · 변이 ${mutants.filter(m => m.caught).length}/${mutants.length} 검출 -> ${f}`);
process.exit(allOk ? 0 : 1);
