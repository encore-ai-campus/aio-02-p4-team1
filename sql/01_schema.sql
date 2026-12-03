-- 편AI점 업무 DB 스키마 — D-07 데이터베이스설계서 v1.0 과 1:1
-- 대상: compose 안 Postgres 17 + pgvector, DB "pyeon" (D-03 1.2절). 여러 번 돌려도 같은 결과(IF NOT EXISTS).
-- 실행: docker exec -i pyeon-db-1 psql -U pyeon -d pyeon -v ON_ERROR_STOP=1 < sql/01_schema.sql
--
-- 이 DB 에 없는 것: 상품 · 판매 · 재고 · 입고 예정 · 공급업체 · 단가 · 소비기한 · 폐기 원장 — 전부 Odoo 가 정본이다(D-07 1절).
-- 여기에는 Odoo 의 ID(product_id · category_id · supplier_id)만 참조값으로 둔다. FK 는 걸 수 없다(다른 DB).

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;   -- gen_random_uuid (PG13+ 는 내장이지만 명시)

-- ───────────── 1. 운영 정책 (F-005 · F-021) ─────────────

CREATE TABLE IF NOT EXISTS policy_item (
    item            TEXT PRIMARY KEY,                       -- 코드 키 (snake_case)
    area            TEXT NOT NULL,                          -- PRD 6.2 영역
    label_ko        TEXT NOT NULL,
    value_type      TEXT NOT NULL CHECK (value_type IN ('number','percent','days','bool','enum','text')),
    unit            TEXT,
    min_value       NUMERIC,
    max_value       NUMERIC,
    default_value   JSONB NOT NULL,                         -- 기능명세서 3절 기본값
    changeable      BOOLEAN NOT NULL DEFAULT TRUE,          -- /정책 으로 바꿀 수 있는가 (승인 유효 범위 · 지정 승인자는 FALSE)
    product_level   BOOLEAN NOT NULL DEFAULT FALSE,         -- 상품별 값이 있는 항목 (Odoo 또는 product_order_rule)
    kb_article_id   TEXT,                                   -- ★ 연결 키: 같은 항목을 다루는 규정 조항 (kb_chunk_*.metadata->>'article_id')
    used_by         TEXT,                                   -- 쓰는 기능 ID
    allowed_values  JSONB                                   -- enum 항목의 허용 값 목록 (D-10 결정 13 · 27) — F-005 검증과 TOOL-104 /정책 변경이 같은 목록을 읽는다. 값은 sql/03_policy_enum.sql
);
-- 이미 만든 DB 에 열 추가 (2026-12-03, D-13 18단계)
ALTER TABLE policy_item ADD COLUMN IF NOT EXISTS allowed_values JSONB;

CREATE TABLE IF NOT EXISTS policy_setting (
    category_id     INTEGER NOT NULL DEFAULT 0,             -- 0 = 매장 전체, 그 밖 = Odoo POS 카테고리 ID
    item            TEXT NOT NULL REFERENCES policy_item(item),
    value           JSONB NOT NULL,
    updated_by      TEXT NOT NULL,                          -- Discord 사용자 ID (세션에서 — LLM 인자 아님)
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (category_id, item)
);

CREATE TABLE IF NOT EXISTS policy_change (
    pc_id           TEXT PRIMARY KEY,                       -- PC-YYYYMMDD-NNN (custom_id pol:ok:<PC>)
    category_id     INTEGER NOT NULL DEFAULT 0,
    item            TEXT NOT NULL REFERENCES policy_item(item),
    old_value       JSONB,                                  -- 없던 값이면 NULL
    new_value       JSONB NOT NULL,
    requested_by    TEXT NOT NULL,
    requested_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    status          TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','applied','cancelled','expired')),
    decided_at      TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_policy_change_item ON policy_change (item, category_id, requested_at DESC);

-- Odoo 에 필드가 없는 상품별 값 (기능명세서 1.4절 주 — 발주 단위 · 최대 발주량). D-07 결정 2
CREATE TABLE IF NOT EXISTS product_order_rule (
    product_id      INTEGER PRIMARY KEY,                    -- Odoo product.product id
    order_multiple  INTEGER NOT NULL DEFAULT 1 CHECK (order_multiple >= 1),
    max_order_qty   INTEGER CHECK (max_order_qty IS NULL OR max_order_qty >= 1),
    note            TEXT,
    updated_by      TEXT NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ───────────── 2. 발주 배치 · 승인 · 초안 (F-003 · F-015 ~ F-020) ─────────────

CREATE TABLE IF NOT EXISTS order_batch (
    batch_id        TEXT PRIMARY KEY,                       -- B-YYYYMMDD-NN
    trigger_kind    TEXT NOT NULL CHECK (trigger_kind IN ('schedule','manual','replan')),
    requested_by    TEXT,                                   -- 수동 · 재제안의 Discord 사용자 ID. 스케줄이면 NULL
    as_of           TIMESTAMPTZ NOT NULL,                   -- ERP 조회 기준 시각
    status          TEXT NOT NULL DEFAULT 'running' CHECK (status IN
                    ('running','posted','approved','rejected','superseded','drafted','failed')),
    superseded_by   TEXT REFERENCES order_batch(batch_id),
    plan_message_id TEXT,                                   -- Discord 계획 메시지 (대체 표시 · 버튼 비활성)
    summary         JSONB,                                  -- 판정별 건수 · 전략 비교 · 합계 (F-015 ①)
    time_pattern    JSONB,                                  -- F-008 판정 결과 (적용 여부 · 이유)
    tokens_in       INTEGER,                                -- F-048: 없으면 NULL (0 으로 두지 않는다)
    tokens_out      INTEGER,
    cost_usd        NUMERIC(10,4),
    n8n_execution_id TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_order_batch_status ON order_batch (status, created_at DESC);

CREATE TABLE IF NOT EXISTS batch_item (
    batch_id        TEXT NOT NULL REFERENCES order_batch(batch_id) ON DELETE CASCADE,
    product_id      INTEGER NOT NULL,
    product_code    TEXT,
    product_name    TEXT NOT NULL,
    category_id     INTEGER,
    category_name   TEXT,
    product_class   TEXT CHECK (product_class IN ('fresh','general','slow')),
    verdict         TEXT NOT NULL CHECK (verdict IN ('recommend','review','none')),
    reason_code     TEXT,
    data_flags      JSONB,                                  -- F-004 항목별 있음 / 없음 / 조회 실패
    policy_applied  JSONB,                                  -- F-005 적용값 + 출처 단계
    forecast        JSONB,                                  -- F-007
    simulation      JSONB,                                  -- F-009 미래 재고 · 품절 시점
    profit_table    JSONB,                                  -- F-010 후보별 손익
    strategies      JSONB,                                  -- F-011 {cons|bal|aggr: {qty, amount, exp_sales, exp_profit, exp_waste, unmet}}
    default_qty     INTEGER,
    explanation     TEXT,                                   -- F-013 (추천 · 검토 필요만)
    verifier        JSONB,                                  -- F-014 결과 · 불일치 내역
    PRIMARY KEY (batch_id, product_id)
);
CREATE INDEX IF NOT EXISTS idx_batch_item_product ON batch_item (product_id, batch_id);
CREATE INDEX IF NOT EXISTS idx_batch_item_category ON batch_item (batch_id, category_id, verdict);

CREATE TABLE IF NOT EXISTS approval_request (
    ar_id           TEXT PRIMARY KEY,                       -- AR-<배치 날짜>-<배치 번호>-<순번>
    batch_id        TEXT NOT NULL REFERENCES order_batch(batch_id),
    seq             INTEGER NOT NULL,
    parent_ar_id    TEXT REFERENCES approval_request(ar_id),-- 수정 · 전략 변경 · 재승인으로 이어진 이전 요청
    created_reason  TEXT NOT NULL CHECK (created_reason IN ('plan','strategy','edit','reapproval')),
    status          TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','used','superseded')),
    strategy        TEXT CHECK (strategy IN ('cons','bal','aggr')),
    lines           JSONB NOT NULL,                         -- [{product_id, qty, amount, warnings[]}]
    total_amount    NUMERIC(14,2) NOT NULL,
    warnings        JSONB,                                  -- 정책 경고 (항목 · 기준값 · 입력값) — 초안 메모로 간다
    message_id      TEXT,
    created_by      TEXT,                                   -- 수정 · 전략 변경을 한 Discord 사용자 ID
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    decision        TEXT CHECK (decision IN ('approved','rejected')),
    decided_by      TEXT,
    decided_at      TIMESTAMPTZ,
    reject_reason   TEXT,
    revalidation    JSONB,                                  -- F-018 결과 · 변동 내역
    UNIQUE (batch_id, seq)
);
-- 배치마다 열린 승인 요청은 하나뿐 (새 요청이 나오면 이전 요청은 superseded)
CREATE UNIQUE INDEX IF NOT EXISTS uq_approval_open_per_batch ON approval_request (batch_id) WHERE status = 'open';

CREATE TABLE IF NOT EXISTS approval_edit (
    id              BIGSERIAL PRIMARY KEY,
    ar_from         TEXT NOT NULL REFERENCES approval_request(ar_id),
    ar_to           TEXT NOT NULL REFERENCES approval_request(ar_id),
    kind            TEXT NOT NULL CHECK (kind IN ('strategy','category_qty')),
    category_id     INTEGER,
    changes         JSONB NOT NULL,                         -- [{product_id, before, after}]
    warnings        JSONB,
    edited_by       TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS purchase_draft (
    id              BIGSERIAL PRIMARY KEY,
    ar_id           TEXT NOT NULL REFERENCES approval_request(ar_id),
    batch_id        TEXT NOT NULL REFERENCES order_batch(batch_id),
    supplier_id     INTEGER NOT NULL,                       -- Odoo res.partner id
    odoo_po_id      INTEGER,
    odoo_po_name    TEXT,                                   -- 초안 번호 (P0xxxx)
    status          TEXT NOT NULL CHECK (status IN ('creating','created','failed')),
    error           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (ar_id, supplier_id)                             -- ★ 같은 승인으로 두 번 만들지 않는다 (F-019 · REQ-023)
);

-- ───────────── 3. 품절 · 일일 마감 (F-023 · F-024 · F-037) ─────────────

CREATE TABLE IF NOT EXISTS stockout_log (
    id              BIGSERIAL PRIMARY KEY,
    product_id      INTEGER NOT NULL,
    occurred_at     TIMESTAMPTZ NOT NULL,
    unmet_qty       INTEGER NOT NULL CHECK (unmet_qty > 0),
    source          TEXT NOT NULL CHECK (source IN ('virtual_sale','manual')),
    reported_by     TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_stockout_product_time ON stockout_log (product_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS daily_close (
    close_date      DATE PRIMARY KEY,                       -- ★ 같은 날 두 번 돌아도 한 번만 (F-023)
    status          TEXT NOT NULL CHECK (status IN ('running','done','partial','failed')),
    waste           JSONB,                                  -- 상품별 폐기 수량 · 원가 (Odoo 폐기 처리 결과 사본)
    retry_products  JSONB,                                  -- 폐기 처리 실패 → 다음 날 재시도
    report          JSONB,                                  -- F-037 집계
    report_message_id TEXT,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ,
    n8n_execution_id TEXT
);

-- ───────────── 4. 문의 대화 (F-027 ~ F-044) ─────────────

-- ★ 세션 테이블 — G-A3 규칙 1 의 근거. 세션 ID(스레드) -> 사용자 식별자. 되묻기 카운터도 여기 둔다
CREATE TABLE IF NOT EXISTS qna_session (
    session_id      TEXT PRIMARY KEY,                       -- Discord 스레드 ID (F-027)
    discord_user_id TEXT NOT NULL,                          -- 스레드를 연 사용자 (/문의 실행자)
    guild_id        TEXT NOT NULL,
    channel_id      TEXT NOT NULL,                          -- 부모 QnA 채널
    status          TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','archived')),
    turn_count      INTEGER NOT NULL DEFAULT 0,
    clarify_count   INTEGER NOT NULL DEFAULT 0,             -- 현재 질문의 되묻기 횟수 (MAX_CLARIFY 와 비교, 답하면 0)
    opened_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_turn_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_qna_session_user ON qna_session (discord_user_id, last_turn_at DESC);

CREATE TABLE IF NOT EXISTS qna_turn (
    id              BIGSERIAL PRIMARY KEY,
    session_id      TEXT NOT NULL REFERENCES qna_session(session_id),
    request_id      TEXT NOT NULL UNIQUE,                   -- 봉투 request_id — 멱등 (409)
    turn_no         INTEGER NOT NULL,
    asked_by        TEXT NOT NULL,                          -- 이 턴의 질문자 Discord ID (스레드에 다른 사람이 쓸 수 있다)
    question        TEXT NOT NULL,
    answer          TEXT,
    route           TEXT CHECK (route IN ('faq','rag','db','compound','handoff')),   -- P-03 슬러그 그대로
    route_reason    TEXT,
    targets         JSONB,                                  -- 조회 대상(상품 · 기간) — F-028 이력 복원이 읽는다
    clarify         JSONB,                                  -- 되묻기 질문 · 선택지
    handoff_reason  TEXT,                                   -- 상시 수단 F-041 로 빠진 사유 (route=handoff 와 구분)
    sources         JSONB,                                  -- [{kind:'kb'|'erp', doc_id, article_id, version, as_of, score}]
    tool_calls      JSONB,
    guardrail       JSONB,
    generation      TEXT CHECK (generation IN ('ok','failed','blocked','giveup')),
    tokens_in       INTEGER,
    tokens_out      INTEGER,
    cost_usd        NUMERIC(10,4),
    n8n_execution_id TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (session_id, turn_no)
);

-- ───────────── 5. 진입 멱등 · 실행 기록 (D-02 공통 · F-047 · F-048) ─────────────

CREATE TABLE IF NOT EXISTS inbound_request (
    request_id      TEXT PRIMARY KEY,                       -- 봉투 request_id. INSERT 충돌 = 409 DUPLICATE_REQUEST
    flow            TEXT NOT NULL CHECK (flow IN ('qna','order','autocomplete','modal')),
    kind            TEXT NOT NULL,
    discord_user_id TEXT NOT NULL,
    received_at     TIMESTAMPTZ NOT NULL,
    status          TEXT NOT NULL DEFAULT 'accepted' CHECK (status IN ('accepted','done','failed','ignored')),
    n8n_execution_id TEXT
);

CREATE TABLE IF NOT EXISTS exec_log (
    id              BIGSERIAL PRIMARY KEY,
    flow            TEXT NOT NULL,                          -- order · qna · daily · alert · ingest · eval
    ref_id          TEXT,                                   -- batch_id · session_id · close_date
    step            TEXT,
    status          TEXT NOT NULL CHECK (status IN ('ok','retry','failed')),
    error_code      TEXT,
    attempt         INTEGER NOT NULL DEFAULT 1,
    duration_ms     INTEGER,
    n8n_execution_id TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_exec_log_ref ON exec_log (flow, ref_id, created_at DESC);

-- ───────────── 6. 지식베이스 (D-08) ─────────────

CREATE TABLE IF NOT EXISTS kb_document (
    doc_id          TEXT PRIMARY KEY,                       -- KB-ORD · KB-INV · KB-RCV · KB-APR · KB-ERP
    title           TEXT NOT NULL,
    version         TEXT NOT NULL,
    effective_date  DATE,
    file_name       TEXT NOT NULL,
    content_sha256  TEXT NOT NULL,
    char_count      INTEGER NOT NULL,                       -- python len() — wc -m 금지 (G-A0)
    loaded_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 청크 테이블은 전략마다 하나 (D-08 청킹 전략 비교). 컬럼 이름은 n8n PGVector 노드 기본값과 글자 그대로 같다:
--   id · text · metadata · embedding   (노드 options.columnNames 를 바꾸지 않는다)
-- metadata 필수 키: doc_id · article_id(KB-RCV-04 형식) · article_title · version · chunk_no · strategy
CREATE TABLE IF NOT EXISTS kb_chunk_article (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    text            TEXT NOT NULL,
    metadata        JSONB NOT NULL,
    embedding       VECTOR(1536) NOT NULL                   -- D-03 공표 차원. D-08 실측이 다르면 이 줄과 D-07 을 고친다
);
CREATE TABLE IF NOT EXISTS kb_chunk_fixed (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    text            TEXT NOT NULL,
    metadata        JSONB NOT NULL,
    embedding       VECTOR(1536) NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_kb_chunk_article_vec ON kb_chunk_article USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_kb_chunk_fixed_vec   ON kb_chunk_fixed   USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_kb_chunk_article_aid ON kb_chunk_article ((metadata->>'article_id'));
CREATE INDEX IF NOT EXISTS idx_kb_chunk_fixed_aid   ON kb_chunk_fixed   ((metadata->>'article_id'));

-- ───────────── 7. 평가 (Q-03 — 자리만) ─────────────

CREATE TABLE IF NOT EXISTS eval_run (
    run_id          TEXT PRIMARY KEY,
    kind            TEXT NOT NULL,                          -- qna · order · judge_check
    config          JSONB,
    summary         JSONB,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS eval_item (
    run_id          TEXT NOT NULL REFERENCES eval_run(run_id) ON DELETE CASCADE,
    item_id         TEXT NOT NULL,                          -- EV-001
    expected_route  TEXT,
    actual_route    TEXT,
    answer          TEXT,
    judge_score     JSONB,
    human_score     JSONB,                                  -- G-A5 사람 채점
    n8n_execution_id TEXT,
    PRIMARY KEY (run_id, item_id)
);
