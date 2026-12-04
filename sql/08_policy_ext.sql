-- 08_policy_ext.sql — /정책 고도화 (F-021 확장 · 2026-12-04 · 사용자 요청 ① ~ ⑤)
--   ① 일일 마감 시각(daily_close_time)이 실제 마감 시각을 정한다 — daily_close 가 30분마다 깨어나 이 값을 본다
--   ② 정기 발주 점검 시각(order_check_time) 추가 — order_schedule 이 30분마다 깨어나 이 값을 본다
--   ③ 상품별 발주 규칙(product_order_rule)을 /정책 상품 으로 · ④ 날씨 보정 규칙(weather_rule)을 /정책 날씨 로 바꾼다
--      → 같은 확인 절차(요청 → 변경 전 · 후 → [변경하기] → 이력)를 쓰도록 policy_change 에 대상 구분 열을 더한다
-- sql/02_seed_policy.sql · sql/07_weather_rule.sql 다음에 실행한다. 여러 번 돌려도 같은 결과
-- 적용: docker exec -i pyeon-db-1 psql -U pyeon -d pyeon -v ON_ERROR_STOP=1 -f - < sql/08_policy_ext.sql

-- ② 정기 발주 점검 시각 — 30분 단위(HH:00 · HH:30). 검증은 tool_policy_set
INSERT INTO policy_item (item, area, label_ko, value_type, unit, min_value, max_value, default_value, changeable, product_level, kb_article_id, used_by) VALUES
 ('order_check_time', '운영', '정기 발주 점검 시각', 'text', NULL, NULL, NULL, '"09:00"', TRUE, FALSE, NULL, 'F-001')
ON CONFLICT (item) DO UPDATE SET area = EXCLUDED.area, label_ko = EXCLUDED.label_ko, value_type = EXCLUDED.value_type,
  default_value = EXCLUDED.default_value, changeable = EXCLUDED.changeable, used_by = EXCLUDED.used_by;
UPDATE policy_item SET used_by = 'F-023 · F-037' WHERE item = 'daily_close_time';

-- ③ ④ 변경 대상 구분 — policy(정책 항목, 기존) · product(상품별 발주 규칙) · weather(날씨 보정 규칙)
--   product: item = order_multiple · max_order_qty, target_id = Odoo product_id, new_value = 바뀐 뒤 규칙 전체 {order_multiple, max_order_qty}
--   weather: item = external_adjust(날씨 보정이 속한 정책 — FK 유지), target_id = rule_id, field = adjust_pct · threshold · active
ALTER TABLE policy_change ADD COLUMN IF NOT EXISTS scope     TEXT NOT NULL DEFAULT 'policy';
ALTER TABLE policy_change ADD COLUMN IF NOT EXISTS target_id TEXT;
ALTER TABLE policy_change ADD COLUMN IF NOT EXISTS field     TEXT;
ALTER TABLE policy_change DROP CONSTRAINT IF EXISTS policy_change_scope_check;
ALTER TABLE policy_change ADD CONSTRAINT policy_change_scope_check CHECK (scope IN ('policy', 'product', 'weather'));
CREATE INDEX IF NOT EXISTS idx_policy_change_target ON policy_change (scope, target_id, decided_at DESC);

COMMENT ON COLUMN policy_change.scope IS 'policy(정책 항목) · product(product_order_rule) · weather(weather_rule) — sql/08_policy_ext.sql';
COMMENT ON COLUMN policy_change.target_id IS 'product: Odoo product_id · weather: rule_id';
COMMENT ON COLUMN policy_change.field IS 'weather: adjust_pct · threshold · active';
