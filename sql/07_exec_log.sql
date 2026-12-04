-- 07_exec_log.sql — 워크플로우 실행 기록 (모든 워크플로우 · 05.리포트/산출물 양식.md 6절 "기록 항목")
-- 기록하는 쪽: 모든 워크플로우의 [LOG] 노드 6개(n8n/tools/add_exec_log.py 가 넣는다)
--   시작: 트리거 → [LOG] 시작 준비 → [LOG] 시작 기록 → [LOG] 입력 복원 → (원래 흐름)
--   종료: (원래 출구) → [LOG] 종료 준비 → [LOG] 종료 기록 → [LOG] 출구 복원
--   실패: error_alert(오류 워크플로우)가 step '오류' · status 'failed' 한 줄을 쓴다
-- 원문 메시지 · 안내문 전문 · 키는 넣지 않는다(양식 6절). 식별자(batch_id · session_id · request_id 등)만 남긴다
-- 적용: docker exec -i pyeon-db-1 psql -U pyeon -d pyeon -f - < sql/07_exec_log.sql   (다시 돌려도 된다)
--
-- 조회 예
--   SELECT * FROM v_exec_run ORDER BY started_at DESC LIMIT 20;                     -- 최근 실행 20건
--   SELECT * FROM v_exec_run WHERE workflow_key = 'order_main' AND started_at > now() - interval '1 day';
--   SELECT * FROM v_exec_failure;                                                   -- 실패 · 미종료
--   SELECT * FROM v_exec_daily ORDER BY day DESC, workflow_key;                      -- 일별 건수 · 성공률 · 처리시간
--   SELECT * FROM exec_trace('1234');                                               -- 한 실행과 같은 시간대의 서브워크플로우 실행
--   SELECT * FROM v_exec_run WHERE ref_id = 'B-20261204-01' ORDER BY started_at;    -- 업무 식별자로 실행 사슬 찾기

-- ───────────── 1. exec_log 확장 (01_schema.sql 5절의 표를 넓힌다) ─────────────

ALTER TABLE exec_log ADD COLUMN IF NOT EXISTS workflow_key  TEXT;    -- manifest key (order_main · tool_stock …)
ALTER TABLE exec_log ADD COLUMN IF NOT EXISTS workflow_name TEXT;    -- n8n 화면 이름
ALTER TABLE exec_log ADD COLUMN IF NOT EXISTS mode          TEXT;    -- 실행 방식(트리거 종류): webhook · schedule · subworkflow · error · manual. 편집기 실행이면 ':test' 가 붙는다
ALTER TABLE exec_log ADD COLUMN IF NOT EXISTS actor         TEXT;    -- 양식 6절 actor: rule · llm · external · system
ALTER TABLE exec_log ADD COLUMN IF NOT EXISTS ref_kind      TEXT;    -- ref_id 의 종류: batch_id · ar_id · session_id · request_id · close_date
ALTER TABLE exec_log ADD COLUMN IF NOT EXISTS status_from   TEXT;    -- 양식 6절 상태 변화(업무 상태). 변화가 없으면 같은 값
ALTER TABLE exec_log ADD COLUMN IF NOT EXISTS status_to     TEXT;
ALTER TABLE exec_log ADD COLUMN IF NOT EXISTS result        TEXT;    -- 결과 요약 코드
ALTER TABLE exec_log ADD COLUMN IF NOT EXISTS items         INTEGER; -- 시작: 입력 항목 수 · 종료: 출력 항목 수
ALTER TABLE exec_log ADD COLUMN IF NOT EXISTS error_node    TEXT;    -- 실패한 노드 이름(error_alert)

-- status 에 'start'(시작 기록)를 더한다
ALTER TABLE exec_log DROP CONSTRAINT IF EXISTS exec_log_status_check;
ALTER TABLE exec_log ADD CONSTRAINT exec_log_status_check CHECK (status IN ('start','ok','retry','failed'));
ALTER TABLE exec_log DROP CONSTRAINT IF EXISTS exec_log_actor_check;
ALTER TABLE exec_log ADD CONSTRAINT exec_log_actor_check CHECK (actor IS NULL OR actor IN ('rule','llm','external','system'));

CREATE INDEX IF NOT EXISTS idx_exec_log_exec ON exec_log (n8n_execution_id, step);
CREATE INDEX IF NOT EXISTS idx_exec_log_wf   ON exec_log (workflow_key, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_exec_log_time ON exec_log (created_at DESC);

COMMENT ON TABLE exec_log IS '워크플로우 실행 기록 — 시작 · 종료 · 오류 한 줄씩(append only). 조회는 v_exec_run (sql/07_exec_log.sql)';
COMMENT ON COLUMN exec_log.id IS '양식 6절 log_id';
COMMENT ON COLUMN exec_log.created_at IS '양식 6절 logged_at';

-- ───────────── 2. 실행 단위 뷰 — 실행 1건 = 1행 ─────────────
-- status: ok(종료 기록 있음) · failed(오류 기록 있음) · running(시작 후 10분 안) · unfinished(시작 후 10분 넘게 종료 · 오류 기록 없음)
-- unfinished 는 서브워크플로우가 실패해 부모만 오류 기록을 남긴 경우, 또는 출구가 0건을 내 종료 기록 노드가 돌지 않은 경우다

CREATE OR REPLACE VIEW v_exec_run AS
WITH s AS (
  SELECT DISTINCT ON (n8n_execution_id) *
  FROM exec_log WHERE step = '시작' AND n8n_execution_id IS NOT NULL
  ORDER BY n8n_execution_id, id
), e AS (
  SELECT DISTINCT ON (n8n_execution_id) *
  FROM exec_log WHERE step = '종료' AND n8n_execution_id IS NOT NULL
  ORDER BY n8n_execution_id, id DESC
), f AS (
  SELECT DISTINCT ON (n8n_execution_id) *
  FROM exec_log WHERE status = 'failed' AND n8n_execution_id IS NOT NULL
  ORDER BY n8n_execution_id, id DESC
)
SELECT
  coalesce(s.n8n_execution_id, f.n8n_execution_id)             AS execution_id,
  s.workflow_key,
  coalesce(s.workflow_name, f.workflow_name)                    AS workflow_name,
  coalesce(s.flow, f.flow)                                      AS flow,
  s.mode,
  e.actor,
  s.ref_kind, s.ref_id,
  CASE WHEN f.id IS NOT NULL THEN 'failed'
       WHEN e.id IS NOT NULL THEN 'ok'
       WHEN now() - s.created_at > interval '10 minutes' THEN 'unfinished'
       ELSE 'running' END                                       AS status,
  e.result, e.status_from, e.status_to,
  coalesce(f.error_code, e.error_code)                          AS error_code,
  f.error_node,
  s.items                                                       AS in_items,
  e.items                                                       AS out_items,
  coalesce(s.created_at, f.created_at)                          AS started_at,
  coalesce(e.created_at, f.created_at)                          AS finished_at,
  coalesce(e.duration_ms,
           CASE WHEN f.id IS NOT NULL AND s.id IS NOT NULL
                THEN (extract(epoch FROM f.created_at - s.created_at) * 1000)::int END) AS duration_ms
FROM s
FULL JOIN f ON f.n8n_execution_id = s.n8n_execution_id
LEFT JOIN e ON e.n8n_execution_id = coalesce(s.n8n_execution_id, f.n8n_execution_id);

COMMENT ON VIEW v_exec_run IS '실행 1건 = 1행 — 상태 · 처리시간 · 결과 · 오류 (sql/07_exec_log.sql)';

-- ───────────── 3. 실패 · 미종료 목록 ─────────────

CREATE OR REPLACE VIEW v_exec_failure AS
SELECT * FROM v_exec_run
WHERE status IN ('failed', 'unfinished')
ORDER BY started_at DESC;

COMMENT ON VIEW v_exec_failure IS '실패 · 미종료 실행 (sql/07_exec_log.sql)';

-- ───────────── 4. 일별 · 워크플로우별 통계 — 실행 결과서 2절 "성공/실패 · 평균 처리시간"의 근거 ─────────────

CREATE OR REPLACE VIEW v_exec_daily AS
SELECT
  (started_at AT TIME ZONE 'Asia/Seoul')::date                  AS day,
  coalesce(workflow_key, '(시작 기록 없음)')                    AS workflow_key,
  count(*)                                                      AS runs,
  count(*) FILTER (WHERE status = 'ok')                         AS ok,
  count(*) FILTER (WHERE status = 'failed')                     AS failed,
  count(*) FILTER (WHERE status = 'unfinished')                 AS unfinished,
  round(100.0 * count(*) FILTER (WHERE status = 'ok') / nullif(count(*) FILTER (WHERE status <> 'running'), 0), 1) AS ok_rate_pct,
  round(avg(duration_ms) FILTER (WHERE status = 'ok'))          AS avg_ms,
  percentile_disc(0.95) WITHIN GROUP (ORDER BY duration_ms) FILTER (WHERE status = 'ok') AS p95_ms,
  max(duration_ms) FILTER (WHERE status = 'ok')                 AS max_ms
FROM v_exec_run
GROUP BY 1, 2;

COMMENT ON VIEW v_exec_daily IS '일별 · 워크플로우별 실행 건수 · 성공률 · 처리시간 (sql/07_exec_log.sql)';

-- ───────────── 5. 실행 추적 — 한 실행과 같은 시간대에 돈 실행들 ─────────────
-- n8n 은 서브워크플로우에 부모 실행 ID 를 넘기지 않는다. 서브워크플로우는 부모의 시작 ~ 끝 사이에 돌므로
-- 그 시간대에 시작한 실행을 모은다. 동시에 다른 요청이 돌았으면 섞일 수 있다 — 그때는 ref_id 로 거른다

CREATE OR REPLACE FUNCTION exec_trace(p_execution_id TEXT)
RETURNS SETOF v_exec_run
LANGUAGE sql STABLE AS $$
  WITH root AS (
    SELECT started_at, coalesce(finished_at, started_at + interval '10 minutes') AS until_at
    FROM v_exec_run WHERE execution_id = p_execution_id
  )
  SELECT r.* FROM v_exec_run r, root
  WHERE r.started_at >= root.started_at AND r.started_at <= root.until_at
  ORDER BY r.started_at, length(r.execution_id), r.execution_id;
$$;

COMMENT ON FUNCTION exec_trace(TEXT) IS '한 실행의 시작 ~ 끝 사이에 시작한 실행(서브워크플로우 포함) — 시간대 기준 (sql/07_exec_log.sql)';
