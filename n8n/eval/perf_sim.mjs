// F-026 성과 검증 시뮬레이터 (P-02 F-026 · 결정 6 · PRD 3절 발주 엔진 성과)
//
// 같은 가상 매장 환경에서 기존 고정 발주와 편AI점 세 전략(보수 · 균형 · 공격)을 평가 월(11월) 하루씩 재생해 지표를 비교한다.
// 편AI점 쪽은 정본 워크플로우 JSON(n8n/workflows/src/order_engine.json)의 [F-005] ~ [F-012] Code 를 그대로 꺼내 Node.js 에서 돌린다
// (engine_handcheck.mjs 와 같은 방식 — 엔진 로직을 다시 쓰지 않는다). n8n 이 떠 있지 않아도 된다.
//
//   입력 1  판매 · 상품 · 공급처 묶음 = TOOL-101 전체 결과(9 ~ 11월)
//           python n8n/tools/n8nctl.py call debug_router --json '{"target":"rule_tool","tool":"odoo_fetch_inputs","args":{"full":true,"batch_id":"SIM-F026","as_of":"2026-12-01T09:00:00+09:00","period_from":"2026-09-01","period_to":"2026-11-30"}}'
//           (2026-12-03 부터 TOOL-101 이 11-03 ~ 12-02 판매를 팀 모의 판매로 바꾼다 — 이 시뮬레이터 입력을 다시 뽑을 때는 pyeon DB 에서
//            UPDATE mock_sales_period SET active = false; 로 끄고 뽑은 뒤 다시 켠다. 커밋된 입력 debug_router_20261203_170547.json 은 Odoo 판매만)
//   입력 2  정책 = order_engine [정책 읽기] SQL 결과(n8n/runs/dev/sim_policy_<날짜>.json — 같은 SQL 을 psql 로)
//
//   node n8n/eval/perf_sim.mjs <입력1.json> <입력2.json>      # 결과: n8n/runs/dev/perf_sim_<ts>.json
//   node n8n/eval/perf_sim.mjs --selfcheck                     # 재고 재생기 자기 검증(G-A0) 만
//
// 시뮬레이션 가정(D-16 이후 41단계 결정 — .progress.md · Q-05 에 같은 문장):
//   ① 분석 = 9 ~ 10월, 평가 = 11월 1 ~ 30일. 평가일 d 의 엔진 입력 판매는 d-1 까지만(평가 월 미래 판매 차단 — F-026 ④)
//   ② 실제 수요 = 11월 실제 판매 수량(일 단위). 판매 가능 재고를 넘는 수요는 미충족
//   ③ 하루 순서: 09:00 발주 결정(입고 전 재고 + 입고 예정을 본다) → 입고 → 판매(남은 기한이 짧은 재고부터) → 마감 폐기(오늘이 마지막 판매일인 남은 재고)
//   ④ 리드타임 = 공급처 리드타임(전 상품 2일) — d 에 낸 발주는 d+2 아침 입고
//   ⑤ 초기 상태(네 방식 같음) = 재고 0 + 11/1 · 11/2 도착 예정 = 기존 방식 하루 발주량. 기존 방식으로 운영하던 매장이 11/1 에 전환하는 상황
//   ⑥ 기존 방식 = 상품별 매일 고정 발주량 = 분석 기간(9 ~ 10월) 일평균 판매 올림, 발주 단위 · 최소 발주량 맞춤(F-026 ② [제안])
//   ⑦ 편AI점 = 매일 엔진 실행, 정책 기본 추천 전략을 그 방식의 전략으로 둔다. 추천(recommend) = 그 수량 발주 · 검토 필요(review) = 그 전략 수량이 있으면 점주가 받아들인다고 보고 발주, 그 전략이 '해당 없음'(공격안 충족률 미달 등)이면 균형안 수량 · 발주 불필요 = 0
//   ⑧ 소비기한 — Odoo 상품 마스터의 소비기한 일수(use_expiration_date · expiration_time)를 그대로 쓴다. 2026-12-03 팀 시드(PYEON-AI-JUMP data/mock_operations ·
//      shelf_life_rules.csv)가 식품 610종에 넣었다(김밥류 1일 · 샌드위치 2일 · 냉장 · 유제품 · 과자 · 냉동 · 주류 등). 소비기한이 없는 상품(비식품 110종)은 기한 없음(이월).
//      이전 판(2026-12-03 15:26)은 신선 100종에만 시뮬레이션 전용 기준표(2 · 3 · 5일)를 썼다. 행사(가격표)는 12-03 부터라 평가 월(11월)에는 없다 — 넣지 않는다
//   ⑨ 품절 기록(stockout_log) = 그 방식의 시뮬레이션 미충족을 엔진 입력에 넣는다(운영에서 F-024 가 쌓는 것과 같은 역할)
//   ⑩ 지표 — 품절 = 품절 시작부터 다시 팔 수 있게 될 때까지를 1건(연속된 미충족 날 = 1건) · 폐기율 = 폐기 ÷ (초기 재고 + 입고) · 폐기 손실 = 폐기 × 매입가 ·
//      평균 재고 금액 = 마감 재고 × 매입가의 일 평균 · 재고 회전율 = 판매 원가 ÷ 평균 재고 금액(월) · 수익성 = 매출 − 판매 원가 − 폐기 손실 ·
//      예측 정확도 = 균형 실행의 도착일(d+2) λ 와 그날 실제 판매(WAPE · 상품별 MAE 평균 · 편향)
//   ⑪ 목표 판정 = 균형 기준(결정 6) — 품절 발생 횟수 20% 이상 감소. 나머지 지표는 PRD 3절 목표가 [결정 대기] 라 수치만 낸다
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const EVAL_FROM = '2026-11-01', EVAL_TO = '2026-11-30', HIST_FROM = '2026-09-01', ANALYSIS_TO = '2026-10-31';
const addDays = (d, n) => new Date(Date.parse(d + 'T00:00:00Z') + n * 86400e3).toISOString().slice(0, 10);
const dayNo = d => Math.round(Date.parse(d + 'T00:00:00Z') / 86400e3);
const daysBetween = (a, b) => dayNo(b) - dayNo(a) + 1;
const r2 = x => Math.round(x * 100) / 100;

// ---------- 소비기한 = Odoo 상품 마스터 값 (가정 ⑧) ----------
export function shelfDays(p) {
  const r = p.expiry && p.expiry.product_rule;
  return r && r.use_expiration_date === true && Number(r.expiration_days) > 0 ? Number(r.expiration_days) : null;
}

// ---------- 재고 재생기 — 한 상품 한 방식 (가정 ③) ----------
// lots: [{q, last(마지막 판매일 dayNo; 기한 없음 = Infinity)}]
export function stepDay(st, d, demand) {
  const dn = dayNo(d);
  // 입고
  for (const a of st.pipe.filter(x => x.date === d)) {
    if (a.q > 0) st.lots.push({ q: a.q, last: st.shelf ? dn + st.shelf - 1 : Infinity });
    st.received += a.q;
  }
  st.pipe = st.pipe.filter(x => x.date !== d);
  // 판매 — 남은 기한이 짧은 재고부터
  st.lots.sort((a, b) => a.last - b.last);
  let need = demand, sold = 0;
  for (const l of st.lots) { if (need <= 0) break; const t = Math.min(l.q, need); l.q -= t; need -= t; sold += t; }
  const unmet = need;
  // 마감 폐기 — 오늘이 마지막 판매일인 남은 재고
  let waste = 0;
  for (const l of st.lots) if (l.last <= dn && l.q > 0) { waste += l.q; l.q = 0; }
  st.lots = st.lots.filter(l => l.q > 0);
  const end = st.lots.reduce((a, l) => a + l.q, 0);
  // 품절 건수 — 연속된 미충족 날은 1건
  if (unmet > 0 && !st.inStockout) st.events++;
  st.inStockout = unmet > 0;
  st.sold += sold; st.unmet += unmet; st.waste += waste; st.demand += demand; st.endSum += end;
  if (unmet > 0) st.unmetLog.push({ d, q: unmet });
  return { sold, unmet, waste, end };
}
const newState = (shelf, pipe) => ({ shelf, lots: [], pipe: pipe.map(x => ({ ...x })), received: 0, sold: 0, unmet: 0, waste: 0, demand: 0, endSum: 0, events: 0, inStockout: false, unmetLog: [], ordered: 0 });

// ---------- 자기 검증 (G-A0) — (a) 정상이 정상으로 (b) 알려진 실패가 실패로 ----------
function selfcheck() {
  const out = [];
  const run = (shelf, pipe, demands, orderFn) => {
    const st = newState(shelf, pipe); let d = '2026-11-01';
    for (const q of demands) { const o = orderFn(d); if (o > 0) { st.pipe.push({ date: addDays(d, 2), q: o }); st.ordered += o; } stepDay(st, d, q); d = addDays(d, 1); }
    return st;
  };
  const init = [{ date: '2026-11-01', q: 3 }, { date: '2026-11-02', q: 3 }];
  // (a) 수요 3 고정 · 매일 3 발주 · 기한 2일 → 품절 0 · 폐기 0
  const a = run(2, init, [3, 3, 3, 3, 3], () => 3);
  out.push({ id: 'SC-1', desc: '정상 — 수요 = 공급이면 품절 0 · 폐기 0 · 미충족 0', pass: a.events === 0 && a.waste === 0 && a.unmet === 0, got: [a.events, a.waste, a.unmet] });
  // (b) 발주 0 → 11/3 부터 품절 연속 = 1건 · 미충족 = 3일 × 3
  const b = run(2, init, [3, 3, 3, 3, 3], () => 0);
  out.push({ id: 'SC-2', desc: '실패 — 발주를 멈추면 연속 품절 1건 · 미충족 9', pass: b.events === 1 && b.unmet === 9, got: [b.events, b.unmet] });
  // (c) 과잉 · 기한 1일 → 매일 남은 만큼 폐기
  const c = run(1, [{ date: '2026-11-01', q: 5 }], [3], () => 0);
  out.push({ id: 'SC-3', desc: '실패 — 기한 1일 · 입고 5 · 수요 3 → 폐기 2', pass: c.waste === 2 && c.sold === 3, got: [c.waste, c.sold] });
  // (d) 품절이 끊겼다 다시 나면 2건
  const d = run(null, [{ date: '2026-11-01', q: 1 }, { date: '2026-11-03', q: 0 }], [2, 0, 2], () => 0);
  out.push({ id: 'SC-4', desc: '품절 사이에 정상일이 있으면 2건', pass: d.events === 2, got: d.events });
  // (e) 기한이 짧은 재고부터 판다 — 기한 없음 재고가 있어도 기한 1일 재고를 먼저
  const e = newState(1, []); e.lots.push({ q: 2, last: Infinity }); e.pipe.push({ date: '2026-11-01', q: 2 });
  stepDay(e, '2026-11-01', 2);
  out.push({ id: 'SC-5', desc: '남은 기한이 짧은 재고부터 판매 → 폐기 0 · 기한 없음 2 남음', pass: e.waste === 0 && e.lots.reduce((s, l) => s + l.q, 0) === 2, got: [e.waste, e.lots] });
  return out;
}

// ---------- 엔진 실행기 — 정본 Code 노드 그대로 ----------
function loadEngine() {
  const wf = JSON.parse(readFileSync(path.join(ROOT, 'n8n/workflows/src/order_engine.json'), 'utf8'));
  const steps = ['[F-005] 정책 적용', '[F-006] 상품 분류', '[F-007] 수요 예측', '[F-008] 시간대 패턴', '[F-009] 미래 재고', '[F-010] 손익표', '[F-011] 전략', '[F-012] 판정']
    .map(name => { const n = wf.nodes.find(x => x.name === name); if (!n) throw new Error(`노드 없음: ${name}`); return new Function('$input', '$', '$execution', n.parameters.jsCode); });
  return (engineInput, policy) => {
    const refs = { '엔진 입력': engineInput, '정책 읽기': { policy } };
    const $ = name => ({ first: () => ({ json: refs[name] }) });
    let cur = { policy };
    for (const f of steps) cur = f({ first: () => ({ json: cur }) }, $, { id: 'sim' })[0].json;
    return cur;
  };
}

function main() {
  const [fetchFile, policyFile] = process.argv.slice(2);
  const sc = selfcheck();
  const scPass = sc.every(x => x.pass);
  if (process.argv.includes('--selfcheck') || !fetchFile) {
    for (const x of sc) console.log(`${x.pass ? 'PASS' : 'FAIL'} ${x.id} ${x.desc} ${JSON.stringify(x.got)}`);
    process.exit(scPass ? 0 : 1);
  }
  if (!scPass) { console.error('자기 검증 실패 — 시뮬레이션을 돌리지 않는다'); process.exit(1); }
  const raw = JSON.parse(readFileSync(fetchFile, 'utf8'));
  const fetch = raw.response || raw;
  const basePolicy = JSON.parse(readFileSync(policyFile, 'utf8'));
  const engine = loadEngine();
  const items = new Map(basePolicy.items.map(i => [i.item, i]));
  const multiple = Number(items.get('order_multiple').default_value) || 1;
  const P = fetch.products;
  const evalDays = []; for (let d = EVAL_FROM; d <= EVAL_TO; d = addDays(d, 1)) evalDays.push(d);
  const nAnalysis = daysBetween(HIST_FROM, ANALYSIS_TO);
  const sales = (p, d) => Number((p.sales.daily || {})[d] || 0);
  // 기존 방식 일일 고정 발주량 (가정 ⑥)
  const fixedQ = new Map(P.map(p => {
    let s = 0; for (let d = HIST_FROM; d <= ANALYSIS_TO; d = addDays(d, 1)) s += sales(p, d);
    const avg = s / nAnalysis; if (avg <= 0) return [p.product_id, 0];
    let q = Math.ceil(avg); const mn = Number(p.supplier && p.supplier.min_qty) || 1;
    q = Math.max(q, mn); q = Math.ceil(q / multiple) * multiple; return [p.product_id, q];
  }));
  const initPipe = p => [{ date: EVAL_FROM, q: fixedQ.get(p.product_id) }, { date: addDays(EVAL_FROM, 1), q: fixedQ.get(p.product_id) }];
  const METHODS = ['legacy', 'cons', 'bal', 'aggr'];
  const state = Object.fromEntries(METHODS.map(m => [m, new Map(P.map(p => [p.product_id, newState(shelfDays(p), initPipe(p))]))]));
  const initialStock = 0;
  const fc = [];   // 예측 정확도 — [pid, date, lambda]
  const dayLog = Object.fromEntries(METHODS.map(m => [m, []]));
  const t0 = Date.now();
  for (const d of evalDays) {
    const lead = 2;
    const prevDay = addDays(d, -1);
    // 09:00 발주 결정
    const orders = { legacy: new Map(P.map(p => [p.product_id, fixedQ.get(p.product_id)])) };
    for (const m of ['cons', 'bal', 'aggr']) {
      const st = state[m];
      const products = P.map(p => {
        const s = st.get(p.product_id); const shelf = s.shelf;
        const daily = {}, dl = {}; let lines = 0, net = 0;
        for (const [k, v] of Object.entries(p.sales.daily || {})) if (k <= prevDay) { daily[k] = v; net += Number(v) || 0; }
        for (const [k, v] of Object.entries(p.sales.daily_lines || {})) if (k <= prevDay) { dl[k] = v; lines += Number(v) || 0; }
        const avail = s.lots.reduce((a, l) => a + l.q, 0);
        const lots = shelf ? s.lots.map((l, i) => ({ lot: `S${i}`, qty: l.q, reserved: 0, expiration_date: addDays('1970-01-01', l.last + 1) + ' 00:00:00' })) : [];
        const incoming = s.pipe.filter(x => x.q > 0).map((x, i) => ({ order: `SIM-${i}`, date_planned: x.date + ' 09:00:00', qty_open: x.q }));
        return { ...p, stock: { on_hand: avail, available: avail },
          sales: { ...p.sales, daily, daily_lines: dl, lines, net_qty: net },
          incoming, stale_drafts: [], promotions: [],
          expiry: { lots, product_rule: shelf ? { use_expiration_date: true, expiration_days: shelf } : { use_expiration_date: false, expiration_days: 0 } },
          flags: { ...p.flags, incoming: incoming.length ? '있음' : '없음', expiry: shelf ? '있음' : p.flags.expiry } };
      });
      const stockouts = [];
      for (const p of P) for (const u of st.get(p.product_id).unmetLog) stockouts.push({ product_id: p.product_id, d: u.d, q: u.q });
      const policy = { ...basePolicy, prev: [], stockouts, settings: [{ category_id: 0, item: 'default_strategy', value: m }] };
      const engineInput = { status: 'ok', batch_id: `SIM-${m}-${d}`, as_of: `${d}T09:00:00+09:00`, period: { from: HIST_FROM, to: prevDay, days: daysBetween(HIST_FROM, prevDay), source: 'sim' }, products };
      const res = engine({ batch_id: engineInput.batch_id, fetch_json: engineInput }, policy);
      if (res.status !== 'ok') throw new Error(`엔진 실패 ${m} ${d}: ${res.status} ${JSON.stringify(res.warnings || '')}`);
      const om = new Map(); const vs = res.verdict_summary || {};
      for (const p of res.products) {
        const v = p.verdict && p.verdict.verdict; const s = p.strategies;
        let q = 0;
        if (v === 'recommend') q = p.verdict.order_qty;
        else if (v === 'review' && s && s[m] && Number.isFinite(s[m].q)) q = s[m].q;
        else if (v === 'review' && s && s.bal && Number.isFinite(s.bal.q)) q = s.bal.q;   // 가정 ⑦ — 해당 없음이면 균형안
        om.set(p.product_id, q);
        if (m === 'bal' && p.forecast && p.forecast.lambda && p.forecast.lambda[lead]) {
          const t = p.forecast.lambda[lead]; if (t.date <= EVAL_TO) fc.push([p.product_id, t.date, t.lambda]);
        }
      }
      orders[m] = om;
      dayLog[m].push({ d, recommend: vs.recommend, review: vs.review, none: vs.none, undecided: vs.undecided, qty: [...om.values()].reduce((a, b) => a + b, 0) });
    }
    dayLog.legacy.push({ d, qty: [...orders.legacy.values()].reduce((a, b) => a + b, 0) });
    // 발주 → 입고 예정, 그리고 하루 재생
    for (const m of METHODS) for (const p of P) {
      const s = state[m].get(p.product_id); const q = orders[m].get(p.product_id) || 0;
      if (q > 0) { s.pipe.push({ date: addDays(d, lead), q }); s.ordered += q; }
      stepDay(s, d, sales(p, d));
    }
    process.stdout.write(`${d} ${Math.round((Date.now() - t0) / 1000)}s\r`);
  }
  // ---------- 지표 ----------
  const cost = p => Number(p.supplier && p.supplier.unit_cost) || Number(p.standard_cost) || 0;
  const metrics = {};
  for (const m of METHODS) {
    let ev = 0, unmet = 0, waste = 0, wasteCost = 0, rev = 0, cogs = 0, invSum = 0, recv = 0, demand = 0, sold = 0, ordAmt = 0, ordQty = 0;
    const byClass = {};
    for (const p of P) {
      const s = state[m].get(p.product_id); const c = cost(p);
      ev += s.events; unmet += s.unmet; waste += s.waste; wasteCost += s.waste * c; rev += s.sold * Number(p.sale_price || 0); cogs += s.sold * c;
      invSum += s.endSum * c; recv += s.received; demand += s.demand; sold += s.sold; ordQty += s.ordered; ordAmt += s.ordered * c;
      const k = p.fresh ? 'fresh' : 'non_fresh'; byClass[k] = byClass[k] || { stockout_events: 0, unmet: 0, waste: 0 };
      byClass[k].stockout_events += s.events; byClass[k].unmet += s.unmet; byClass[k].waste += s.waste;
    }
    const avgInv = invSum / evalDays.length;
    metrics[m] = { stockout_events: ev, unmet_qty: unmet, fill_rate_pct: r2(sold / demand * 100), demand_qty: demand, sold_qty: sold,
      waste_qty: waste, waste_rate_pct: r2(waste / (initialStock + recv) * 100), waste_cost: Math.round(wasteCost),
      avg_inventory_value: Math.round(avgInv), inventory_turnover: r2(cogs / avgInv), revenue: Math.round(rev), cogs: Math.round(cogs),
      profit: Math.round(rev - cogs - wasteCost), order_qty: ordQty, order_amount: Math.round(ordAmt), by_class: byClass };
  }
  // 기존 대비 감소율 — 기존 값이 0 이면 건수 차이만(F-026 예외)
  const KEYS = ['stockout_events', 'unmet_qty', 'waste_qty', 'waste_rate_pct', 'waste_cost', 'avg_inventory_value'];
  const vsLegacy = {};
  for (const m of ['cons', 'bal', 'aggr']) vsLegacy[m] = Object.fromEntries(KEYS.map(k => {
    const b = metrics.legacy[k], v = metrics[m][k];
    return [k, b === 0 ? { diff: r2(v - b), note: '기존 0 — 차이만' } : { reduction_pct: r2((b - v) / b * 100) }];
  }).concat([['inventory_turnover', { change_pct: r2((metrics[m].inventory_turnover - metrics.legacy.inventory_turnover) / metrics.legacy.inventory_turnover * 100) }],
             ['profit', { change: metrics[m].profit - metrics.legacy.profit }]]));
  // 예측 정확도 (균형 실행)
  const actual = new Map(P.map(p => [p.product_id, p]));
  let absErr = 0, act = 0, bias = 0; const perP = new Map();
  for (const [pid, d, l] of fc) { const a = sales(actual.get(pid), d); absErr += Math.abs(a - l); act += a; bias += l - a;
    const x = perP.get(pid) || { e: 0, n: 0 }; x.e += Math.abs(a - l); x.n++; perP.set(pid, x); }
  const maeList = [...perP.values()].map(x => x.e / x.n);
  const forecast = { pairs: fc.length, target_day: '도착일(d+2)', wape_pct: r2(absErr / act * 100), mae_product_avg: r2(maeList.reduce((a, b) => a + b, 0) / maeList.length), bias_pct: r2(bias / act * 100) };
  // 카테고리별 분산/평균 비 재측정 (F-026 ⑤ · 9 ~ 11월 91일 · 판매량 가중 평균)
  const disp = {};
  for (const p of P) {
    const xs = []; for (let d = HIST_FROM; d <= EVAL_TO; d = addDays(d, 1)) xs.push(sales(p, d));
    const mean = xs.reduce((a, b) => a + b, 0) / xs.length; if (mean <= 0) continue;
    const v = xs.reduce((a, b) => a + (b - mean) ** 2, 0) / (xs.length - 1);
    const k = p.category; disp[k] = disp[k] || { w: 0, s: 0, n: 0 }; disp[k].w += mean; disp[k].s += (v / mean) * mean; disp[k].n++;
  }
  const dispersion = Object.fromEntries(Object.entries(disp).map(([k, x]) => [k, { ratio: r2(x.s / x.w), products: x.n, over_1_5: x.s / x.w > 1.5 }]));
  // 목표 판정 (가정 ⑪)
  const red = vsLegacy.bal.stockout_events.reduction_pct;
  const judgement = { basis: '균형(결정 6)', metric: '품절 발생 횟수', target: '20% 이상 감소', bal_reduction_pct: red ?? null,
    result: red === undefined ? '판정 불가(기존 0)' : red >= 20 ? '달성' : '미달', aggr_reduction_pct: vsLegacy.aggr.stockout_events.reduction_pct ?? null };
  const out = { tool: 'perf_sim', generated_at: new Date().toISOString(), elapsed_s: Math.round((Date.now() - t0) / 1000),
    inputs: { fetch: path.relative(ROOT, path.resolve(fetchFile)), policy: path.relative(ROOT, path.resolve(policyFile)), products: P.length, eval: [EVAL_FROM, EVAL_TO], analysis: [HIST_FROM, ANALYSIS_TO] },
    selfcheck: sc, metrics, vs_legacy: vsLegacy, judgement, forecast, dispersion, daily: dayLog };
  const dir = path.join(ROOT, 'n8n/runs/dev'); mkdirSync(dir, { recursive: true });
  const ts = new Date(Date.now() + 9 * 3600e3).toISOString().replace(/[-:T]/g, '').slice(0, 12).replace(/(\d{8})(\d{4})/, '$1_$2');
  const f = path.join(dir, `perf_sim_${ts}.json`);
  writeFileSync(f, JSON.stringify(out, null, 2));
  console.log('');
  for (const m of METHODS) { const x = metrics[m];
    console.log(`${m.padEnd(6)} 품절 ${x.stockout_events} · 미충족 ${x.unmet_qty} · 충족률 ${x.fill_rate_pct}% · 폐기 ${x.waste_qty} (${x.waste_rate_pct}%, ${x.waste_cost}원) · 평균 재고 ${x.avg_inventory_value}원 · 회전 ${x.inventory_turnover} · 수익 ${x.profit}원`); }
  console.log('판정', JSON.stringify(judgement));
  console.log('예측', JSON.stringify(forecast));
  console.log('->', path.relative(ROOT, f));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
