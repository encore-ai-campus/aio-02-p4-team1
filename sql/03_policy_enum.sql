-- enum 정책 항목의 허용 값 (D-13 18단계 · D-10 결정 13 · 27). sql/02_seed_policy.sql 다음에 실행한다. 여러 번 돌려도 같은 결과
-- 실행: docker exec -i pyeon-db-1 psql -U pyeon -d pyeon -v ON_ERROR_STOP=1 < sql/03_policy_enum.sql
-- F-005(정책 적용)는 목록 밖 값을 경고하고 다음 단계 값으로 내려가며, TOOL-104(/정책 변경)는 목록 밖 값을 거부한다
--   default_strategy      cons(보수) · bal(균형) · aggr(공격)      — batch_item.strategy · approval_request.strategy CHECK 와 같은 값
--   *_rule (예외 정책)     review(검토 필요) · none(발주 불필요)    — F-012 판정 값(batch_item.verdict). recommend 는 예외 처리의 의미가 없어 뺀다
UPDATE policy_item SET allowed_values = '["cons","bal","aggr"]'::jsonb WHERE item = 'default_strategy';
UPDATE policy_item SET allowed_values = '["review","none"]'::jsonb WHERE item IN ('new_product_rule', 'promo_rule', 'discontinued_rule', 'slow_mover_rule');
