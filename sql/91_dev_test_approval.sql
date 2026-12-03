-- dev 전용 승인 요청 시험 데이터 (D-13 17단계 · TOOL-103 create_purchase_draft · F-019). prod 에서는 실행하지 않는다
-- F-015 ~ F-018(승인 요청 · 결정 · 재검증)이 아직 없어서, 그 결과에 해당하는 행을 직접 넣고 초안 생성만 시험한다
-- 열린(open) 승인 요청은 배치마다 하나(uq_approval_open_per_batch)라 갈래마다 배치를 나눈다
-- 줄(lines) = [{product_id, qty, amount, unit_cost, supplier_id, warnings[]}] — supplier_id · unit_cost 는 F-015 가 엔진 결과(TOOL-102 supplier · optimization.cost)에서 채운다(D-10 결정 23)
-- 지우기: sql/91_dev_test_approval.sql 맨 아래 주석의 DELETE (Odoo 에 생긴 시험 초안은 D-10 TOOL-103 절의 정리 방법으로)
INSERT INTO order_batch (batch_id, trigger_kind, requested_by, as_of, status)
VALUES ('B-20261203-T1', 'manual', 'test-owner', '2026-12-03 09:00+09', 'approved'),
       ('B-20261203-T2', 'manual', 'test-owner', '2026-12-03 09:00+09', 'posted'),
       ('B-20261203-T3', 'manual', 'test-owner', '2026-12-03 09:00+09', 'approved'),
       ('B-20261203-T4', 'manual', 'test-owner', '2026-12-03 09:00+09', 'approved')
ON CONFLICT (batch_id) DO NOTHING;

INSERT INTO approval_request (ar_id, batch_id, seq, created_reason, status, strategy, lines, total_amount, warnings, decision, decided_by, decided_at, revalidation)
VALUES
 -- 1 정상: 승인 · 재검증 통과 · 결정한 사람 test-owner
 ('AR-20261203-T1-1', 'B-20261203-T1', 1, 'plan', 'open', 'bal',
  '[{"product_id":196,"qty":11,"amount":21450,"unit_cost":1950,"supplier_id":58,"warnings":[]},{"product_id":197,"qty":2,"amount":3900,"unit_cost":1950,"supplier_id":58,"warnings":[]}]',
  25350, '[{"item":"daily_budget","limit":1000000,"value":25350}]', 'approved', 'test-owner', '2026-12-03 09:30+09', '{"result":"pass"}'),
 -- 2 승인 안 됨
 ('AR-20261203-T2-1', 'B-20261203-T2', 1, 'plan', 'open', 'bal',
  '[{"product_id":196,"qty":11,"amount":21450,"unit_cost":1950,"supplier_id":58,"warnings":[]}]', 21450, NULL, NULL, NULL, NULL, NULL),
 -- 3 대체됨
 ('AR-20261203-T1-0', 'B-20261203-T1', 0, 'edit', 'superseded', 'bal',
  '[{"product_id":196,"qty":11,"amount":21450,"unit_cost":1950,"supplier_id":58,"warnings":[]}]', 21450, NULL, 'approved', 'test-owner', '2026-12-03 09:31+09', '{"result":"pass"}'),
 -- 4 재검증 기록 없음
 ('AR-20261203-T3-1', 'B-20261203-T3', 1, 'plan', 'open', 'bal',
  '[{"product_id":196,"qty":11,"amount":21450,"unit_cost":1950,"supplier_id":58,"warnings":[]}]', 21450, NULL, 'approved', 'test-owner', '2026-12-03 09:32+09', NULL),
 -- 5 공급처 없는 줄
 ('AR-20261203-T4-1', 'B-20261203-T4', 1, 'plan', 'open', 'bal',
  '[{"product_id":196,"qty":11,"amount":21450,"unit_cost":1950,"supplier_id":58,"warnings":[]},{"product_id":198,"qty":1,"amount":1950,"unit_cost":1950,"supplier_id":null,"warnings":[]}]',
  23400, NULL, 'approved', 'test-owner', '2026-12-03 09:33+09', '{"result":"pass"}')
ON CONFLICT (ar_id) DO NOTHING;

-- 지우기(시험 후):
-- DELETE FROM purchase_draft WHERE batch_id LIKE 'B-20261203-T_';
-- DELETE FROM approval_request WHERE batch_id LIKE 'B-20261203-T_';
-- DELETE FROM order_batch WHERE batch_id LIKE 'B-20261203-T_';
