-- F-050 날씨 보정 규칙표 (2026-12-04 · 확장 기능). sql/02_seed_policy.sql 다음에 실행한다. 여러 번 돌려도 같은 결과
-- 실행: docker compose -f compose/compose.yml --env-file .env exec -T db sh -c 'psql -U "$POSTGRES_USER" -d pyeon -v ON_ERROR_STOP=1' < sql/07_weather_rule.sql
-- 엔진 F-007 이 날짜별 예보(Open-Meteo, TOOL-101 묶음의 weather)에 맞는 규칙의 adjust_pct 를 카테고리별로 더하고, 합을 정책 external_adjust_cap(±20%) 안으로 자른 뒤 λ 에 곱한다
-- pos_category = Odoo POS 카테고리 이름(상품의 첫 POS 카테고리) · '*' = 전체. metric = tmax · tmin(℃) · rain_mm(일 강수량) · rain_prob(최대 강수확률 %)
-- 값은 전부 [가정] — 편의점 업계에서 흔히 말하는 방향(더우면 음료 · 빙과 · 맥주, 비 오면 우산 · 라면, 큰비면 방문 감소)만 옮겼다. 효과 검증은 하지 않는다(R-2 · 모의 판매에 날씨 효과 없음)
CREATE TABLE IF NOT EXISTS weather_rule (
  rule_id      text PRIMARY KEY,
  pos_category text    NOT NULL,
  metric       text    NOT NULL CHECK (metric IN ('tmax', 'tmin', 'rain_mm', 'rain_prob')),
  op           text    NOT NULL CHECK (op IN ('>=', '<=')),
  threshold    numeric NOT NULL,
  adjust_pct   numeric NOT NULL CHECK (adjust_pct BETWEEN -50 AND 50),
  note         text,
  active       boolean NOT NULL DEFAULT true,
  updated_at   timestamptz NOT NULL DEFAULT now()
);
INSERT INTO weather_rule (rule_id, pos_category, metric, op, threshold, adjust_pct, note) VALUES
 ('WR-01', '음료',        'tmax',      '>=', 28, 15, '[가정] 무더위 — 음료 수요 증가'),
 ('WR-02', '음료',        'tmax',      '<=',  5, -10, '[가정] 추위 — 찬 음료 감소'),
 ('WR-03', '냉동',        'tmax',      '>=', 28, 20, '[가정] 무더위 — 빙과 수요 증가'),
 ('WR-04', '냉동',        'tmax',      '<=',  5, -15, '[가정] 추위 — 빙과 감소'),
 ('WR-05', '주류',        'tmax',      '>=', 28, 10, '[가정] 무더위 — 맥주 수요 증가'),
 ('WR-06', '식료',        'rain_mm',   '>=',  5, 10, '[가정] 비 — 컵라면 · 즉석식품 증가'),
 ('WR-07', '식료',        'tmax',      '<=',  5,  5, '[가정] 추위 — 따뜻한 즉석식품 증가'),
 ('WR-08', '잡화',        'rain_prob', '>=', 60, 20, '[가정] 비 예보 — 우산 등 잡화 증가'),
 ('WR-09', '*',           'rain_mm',   '>=', 20, -5, '[가정] 큰비 — 매장 방문 감소(전체)')
ON CONFLICT (rule_id) DO UPDATE SET pos_category = EXCLUDED.pos_category, metric = EXCLUDED.metric, op = EXCLUDED.op,
  threshold = EXCLUDED.threshold, adjust_pct = EXCLUDED.adjust_pct, note = EXCLUDED.note, updated_at = now();
-- external_adjust 는 이제 F-050(날씨)만 쓴다(F-051 제외 2026-12-04)
UPDATE policy_item SET used_by = 'F-050', label_ko = '외부 환경(날씨) 반영 여부' WHERE item = 'external_adjust';
