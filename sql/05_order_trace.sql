-- 05_order_trace.sql — F-020 발주 이력 추적 조회 (REQ-024 · SCR-904 업무 DB 조회)
-- 초안 번호(Odoo PO) → 승인 요청(수정 · 재승인 사슬) → 배치를 한 행으로 거슬러 찾는다. 쓰지 않는다(뷰만).
-- 적용: docker exec <db 컨테이너> psql -U <user> -d pyeon -f - < sql/05_order_trace.sql   (다시 돌려도 된다 — CREATE OR REPLACE)
-- 사용 예: SELECT * FROM v_order_trace WHERE odoo_po_name = 'P00022';
--          SELECT * FROM v_order_trace WHERE batch_id = 'B-20261203-08' ORDER BY ar_seq;
-- 사용자 식별자: 결정자 · 요청자 · 수정자는 Discord ID 그대로 둔다(업무 DB 안에서만 — 외부 LLM 에 보내지 않는다, REG-003)

CREATE OR REPLACE VIEW v_order_trace AS
WITH RECURSIVE chain AS (
  -- 승인 요청마다 처음 계획(plan)까지 거슬러 올라간 경로 — 수정(edit) · 전략(strategy) · 재승인(reapproval)
  SELECT a.ar_id, a.ar_id AS root_ar_id, ARRAY[a.created_reason] AS reasons, 0 AS depth
  FROM approval_request a WHERE a.parent_ar_id IS NULL
  UNION ALL
  SELECT c.ar_id, ch.root_ar_id, ch.reasons || c.created_reason, ch.depth + 1
  FROM approval_request c JOIN chain ch ON c.parent_ar_id = ch.ar_id
)
SELECT
  b.batch_id, b.trigger_kind, b.requested_by, b.as_of AS batch_as_of, b.status AS batch_status, b.plan_message_id,
  (SELECT count(*) FROM batch_item i WHERE i.batch_id = b.batch_id) AS batch_items,
  a.ar_id, a.seq AS ar_seq, a.parent_ar_id, ch.root_ar_id, array_to_string(ch.reasons, ' > ') AS ar_path,
  a.created_reason, a.status AS ar_status, a.strategy, jsonb_array_length(a.lines) AS ar_lines, a.total_amount,
  a.warnings, a.created_by, a.created_at AS ar_created_at,
  a.decision, a.decided_by, a.decided_at, a.revalidation->>'result' AS revalidation_result,
  d.supplier_id, d.odoo_po_id, d.odoo_po_name, d.status AS draft_status, d.error AS draft_error, d.created_at AS draft_created_at
FROM approval_request a
JOIN order_batch b ON b.batch_id = a.batch_id
LEFT JOIN chain ch ON ch.ar_id = a.ar_id
LEFT JOIN purchase_draft d ON d.ar_id = a.ar_id;

COMMENT ON VIEW v_order_trace IS 'F-020 발주 이력 추적 — 초안 → 승인 요청 사슬 → 배치 (sql/05_order_trace.sql)';
