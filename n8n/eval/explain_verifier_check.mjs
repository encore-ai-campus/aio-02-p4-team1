// F-014 Verifier 규칙 자기 검증(G-A0 양방향) — 정본 order_check.json 의 [N-27] 설명 검증 코드에서 공통 규칙을 꺼내 그대로 돌린다
// 실행: node n8n/eval/explain_verifier_check.mjs  (정상 설명 2 통과 · 지어낸 숫자 · 금지 표현 · 길이 · 빈 값 7 실패 · JSON 형식 4)
import fs from 'fs';
const wf = JSON.parse(fs.readFileSync(new URL('../workflows/src/order_check.json', import.meta.url), 'utf8'));
const code = wf.nodes.find(n => n.name === '[N-27] 설명 검증').parameters.jsCode;
const a = code.indexOf('// ── F-013 · F-014 공통'); const C = code.slice(a, code.indexOf('\nconst P = ', a));
const { checkText, allowedOf, parseOut } = new Function(C + '; return { checkText, allowedOf, parseOut };')();
const it = { id: 196, 상품: '하이트)하이트병500ML', 판정: '추천', 기본추천: { 전략: '균형', 수량: 11, 금액: 21450 }, 예상수요: { 최근14일_하루평균: 1.8, 요일별: ['금 2.6', '토 2.3'] }, 재고: { 현재: 2, 품절예상: 'D+1' }, 전략: { 보수: { 수량: 3 }, 공격: { 수량: 11 } } };
const A = allowedOf(it);
const cases = [
  ['정상 — 입력 숫자만', '금요일 예상 수요가 2.6으로 높아 D+1 품절이 예상됩니다. 보수 3개와 균형 11개 차이는 미충족 예상에서 옵니다.', true],
  ['정상 — 숫자 없음 · 상품명 숫자', '하이트병500ML 은 주말 수요가 늘 것으로 예상됩니다.', true],
  ['지어낸 숫자(합계 계산)', '보수와 균형의 차이는 8개입니다.', false],
  ['지어낸 금액', '균형 기준 21,500원이 예상됩니다.', false],
  ['단정 표현', '금요일에는 반드시 품절됩니다.', false],
  ['평가 표현', '균형이 최적 수량입니다.', false],
  ['완료 표현', '11개를 발주했습니다.', false],
  ['길이 초과', '가'.repeat(121), false],
  ['빈 설명', '', false],
];
let pass = 0;
for (const [name, t, ok] of cases) { const bad = checkText(t, A, 120); const got = bad.length === 0; console.log(got === ok ? 'OK  ' : 'FAIL', name, '→', got ? '통과' : bad.join(', ')); if (got === ok) pass++; }
const jsonCases = [['정상 JSON', '{"items":[{"product_id":196,"note":"x"}],"summary":""}', true], ['코드블록 감싼 JSON', '```json\n{"items":[],"summary":""}\n```', true], ['깨진 JSON', '{"items":[{"product_id":196,', false], ['items 없음', '{"summary":"a"}', false]];
for (const [name, t, ok] of jsonCases) { const got = !!parseOut(t); console.log(got === ok ? 'OK  ' : 'FAIL', name); if (got === ok) pass++; }
console.log(`${pass}/${cases.length + jsonCases.length}`); if (pass !== cases.length + jsonCases.length) process.exit(1);
