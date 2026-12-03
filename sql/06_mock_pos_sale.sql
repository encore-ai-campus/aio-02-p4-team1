-- 모의 POS 판매 (2026-12-03) — 팀 저장소 PYEON-AI-JUMP data/mock_pos_sales/<기간>/ 의 원본 CSV 를 담는다
-- 발주 엔진 입력(TOOL-101 odoo_fetch_inputs)이 이 기간의 판매를 Odoo POS 대신 여기서 읽는다(같은 기간 이중 집계 금지 — 팀 README)
-- Odoo POS 이력은 바꾸지 않는다. 적재는 scripts/load_mock_pos_sales.py (기본 미리보기 · --apply 로 적재)
-- 여러 번 돌려도 같은 결과 (IF NOT EXISTS)

CREATE TABLE IF NOT EXISTS mock_sales_period (
  source      TEXT PRIMARY KEY,                -- 팀 저장소 폴더 경로 (예: data/mock_pos_sales/2026-11-03_to_2026-12-02)
  date_from   DATE NOT NULL,                   -- KST 날짜 — 이 기간의 판매는 모의 판매로 바꾼다
  date_to     DATE NOT NULL,
  raw_sha256  TEXT NOT NULL,                   -- 원본 CSV 지문 (팀 검증 요약과 대조)
  lines       INTEGER NOT NULL,
  qty         NUMERIC NOT NULL,
  active      BOOLEAN NOT NULL DEFAULT TRUE,   -- false 면 TOOL-101 이 쓰지 않는다(Odoo 판매로 돌아간다)
  loaded_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (date_from <= date_to)
);

CREATE TABLE IF NOT EXISTS mock_pos_sale (
  id            BIGSERIAL PRIMARY KEY,
  source        TEXT NOT NULL REFERENCES mock_sales_period(source) ON DELETE CASCADE,
  sold_at       TIMESTAMPTZ NOT NULL,          -- 원본 sale_datetime_kst (+09:00)
  order_ref     TEXT NOT NULL,                 -- 모의 주문 ID(날짜 × 시간 버킷 — 실제 영수증 아님)
  product_code  TEXT NOT NULL,                 -- Odoo default_code (PC 마다 다른 product id 대신 코드로 잇는다)
  qty           NUMERIC NOT NULL,
  unit_price    NUMERIC
);
CREATE INDEX IF NOT EXISTS mock_pos_sale_src_time ON mock_pos_sale (source, sold_at);
