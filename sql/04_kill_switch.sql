-- 킬 스위치 — D-12 8.2절: 업무 DB 플래그를 진입(N-03 · N-22)이 매 실행 읽는다. 다음 요청부터 반영(재기동 · 재배포 없음)
-- 끄기 = /정책 변경(승인자) 또는 아래 SQL 1줄. 꺼지면 QnA 는 LLM 0회 · 고정 문구, 발주 점검은 계산 · 게시는 하고 AI 설명(F-013)만 뺀다
--   끄기: INSERT INTO policy_setting (category_id, item, value, updated_by) VALUES (0, 'ai_enabled', 'false', 'sql') ON CONFLICT (category_id, item) DO UPDATE SET value = EXCLUDED.value, updated_by = EXCLUDED.updated_by, updated_at = now();
--   켜기: 같은 문장에 'true'
BEGIN;
INSERT INTO policy_item (item, area, label_ko, value_type, unit, min_value, max_value, default_value, changeable, product_level, kb_article_id, used_by)
VALUES ('ai_enabled', 'AI 사용', 'AI 사용(킬 스위치)', 'bool', NULL, NULL, NULL, 'true', TRUE, FALSE, NULL, 'F-013 · F-024 ~ F-032 · N-03 · N-22')
ON CONFLICT (item) DO NOTHING;
COMMIT;
