-- 운영 정책 항목 · 기본값 시드 — 기능명세서 3절 표와 1:1 (D-07 6절)
-- 정책 설정값(policy_setting)은 비워 둔다 — 비어 있으면 F-005 가 기본값(default_value)을 쓴다.
-- kb_article_id = 같은 항목을 다루는 규정 조항 (C-7 차이 표시 · compound 경로의 연결 키)
-- 2026-12-03: 지식베이스를 팀 규정집(00.통합자료실/팀규정집)으로 교체 — 주제가 실제로 맞는 조항만 잇고 나머지는 NULL (D-08 3.1절)
-- 여러 번 돌려도 같은 결과 (ON CONFLICT DO UPDATE)

INSERT INTO policy_item (item, area, label_ko, value_type, unit, min_value, max_value, default_value, changeable, product_level, kb_article_id, used_by) VALUES
 ('analysis_days',          '수요 예측',     '분석 기간',                         'days',    '일',  14,   180, '56',        TRUE,  FALSE, NULL,        'F-007'),
 ('recent_weight',          '수요 예측',     '최근 판매 가중치',                  'number',  NULL,  0,     1, '0.5',       TRUE,  FALSE, NULL,        'F-007'),
 ('weekday_adjust',         '수요 예측',     '요일 반영',                         'bool',    NULL, NULL, NULL, 'true',      TRUE,  FALSE, NULL,        'F-007'),
 ('weekday_min_samples',    '수요 예측',     '요일 계수 최소 표본',               'number',  '건',   7,   365, '28',        TRUE,  FALSE, NULL,        'F-007'),
 ('safety_stock',           '재고 정책',     '안전재고',                          'number',  '개',   0,   999, '0',         TRUE,  TRUE,  NULL       , 'F-009 · F-010'),
 ('target_cover_days',      '재고 정책',     '목표 재고 보유 기간',               'days',    '일',   1,    30, '3',         TRUE,  FALSE, NULL,        'F-006 · F-010'),
 ('target_fill_rate',       '재고 정책',     '목표 판매 충족률',                  'percent', '%',   50,   100, '95',        TRUE,  FALSE, NULL,        'F-011'),
 ('slow_mover_threshold',   '재고 정책',     '저회전 기준 (일평균 판매)',         'number',  '개',   0,    10, '0.5',       TRUE,  FALSE, NULL       , 'F-006'),
 ('min_order_qty',          '발주 정책',     '최소 발주량',                       'number',  '개',   1,   999, '1',         TRUE,  TRUE,  'KB-PUR-01', 'F-005 · F-010'),
 ('order_multiple',         '발주 정책',     '발주 단위',                         'number',  '개',   1,   999, '1',         TRUE,  TRUE,  'KB-PUR-01', 'F-005 · F-010'),
 ('lead_time_days',         '발주 정책',     '공급 리드타임',                     'days',    '일',   0,    14, '2',         TRUE,  TRUE,  'KB-PUR-01', 'F-005 · F-010'),
 ('max_order_qty',          '발주 정책',     '최대 발주량',                       'number',  '개',   1,  9999, 'null',      TRUE,  TRUE,  NULL       , 'F-010 · F-016'),
 ('holding_cost_rate',      '발주 정책',     '보유 비용률 (판매 기간당)',         'percent', '%',    0,   100, '2',         TRUE,  FALSE, NULL,        'F-010'),
 ('min_sellable_days',      '소비기한 정책', '최소 잔여 판매 가능 기간',          'days',    '일',   0,    30, '0',         TRUE,  FALSE, 'KB-EXP-01', 'F-009'),
 ('waste_tolerance',        '소비기한 정책', '예상 폐기 허용 수준',               'percent', '%',    0,   100, '5',         TRUE,  FALSE, NULL,        'F-011'),
 ('default_strategy',       '최적화 전략',   '기본 추천 전략',                    'enum',    NULL, NULL, NULL, '"bal"',     TRUE,  FALSE, NULL,        'F-011 · F-015'),
 ('new_product_rule',       '예외 정책',     '신상품 (판매 이력 14일 미만)',      'enum',    NULL, NULL, NULL, '"review"',  TRUE,  FALSE, NULL       , 'F-006 · F-012'),
 ('promo_rule',             '예외 정책',     '행사 상품',                         'enum',    NULL, NULL, NULL, '"review"',  TRUE,  FALSE, NULL       , 'F-012'),
 ('discontinued_rule',      '예외 정책',     '판매 중단 상품',                    'enum',    NULL, NULL, NULL, '"none"',    TRUE,  FALSE, NULL       , 'F-012'),
 ('slow_mover_rule',        '예외 정책',     '저회전 상품 (재고 1개 이상이면)',   'enum',    NULL, NULL, NULL, '"none"',    TRUE,  FALSE, NULL       , 'F-006'),
 ('external_adjust',        '외부 환경',     '외부 환경 반영 여부',               'bool',    NULL, NULL, NULL, 'false',     TRUE,  FALSE, NULL,        'F-050 · F-051'),
 ('external_adjust_cap',    '외부 환경',     '외부 환경 보정 상한',               'percent', '%',    0,   100, '20',        TRUE,  FALSE, NULL,        'F-050'),
 ('daily_budget',           '예산 정책',     '일일 발주 예산',                    'number',  '원',   0,  NULL, 'null',      TRUE,  FALSE, NULL       , 'F-052'),
 ('approval_validity',      '승인',          '승인 요청 유효 범위',               'text',    NULL, NULL, NULL, '"다음 계획 게시 전까지 · 1회용"', FALSE, FALSE, NULL       , 'F-017'),
 ('reapproval_total_pct',   '승인',          '재승인 허용 범위 (합계 변동)',      'percent', '%',    0,    50, '3',         TRUE,  FALSE, NULL,        'F-018'),
 ('approver',               '승인',          '지정 승인자',                       'text',    NULL, NULL, NULL, '"발주 채널을 볼 수 있는 서버 멤버"', FALSE, FALSE, NULL       , 'F-045'),
 ('history_turns',          '대화',          '이력 복원 턴 수',                   'number',  '턴',   0,    20, '6',         TRUE,  FALSE, NULL,        'F-028'),
 ('max_clarify',            '대화',          '되묻기 상한 (한 질문당)',           'number',  '회',   0,     5, '2',         FALSE, FALSE, NULL,        'F-042'),
 ('daily_close_time',       '운영',          '일일 마감 시각',                    'text',    NULL, NULL, NULL, '"23:00"',   TRUE,  FALSE, NULL       , 'F-023 · F-037')
ON CONFLICT (item) DO UPDATE SET
  area = EXCLUDED.area, label_ko = EXCLUDED.label_ko, value_type = EXCLUDED.value_type, unit = EXCLUDED.unit,
  min_value = EXCLUDED.min_value, max_value = EXCLUDED.max_value, default_value = EXCLUDED.default_value,
  changeable = EXCLUDED.changeable, product_level = EXCLUDED.product_level, kb_article_id = EXCLUDED.kb_article_id,
  used_by = EXCLUDED.used_by;
