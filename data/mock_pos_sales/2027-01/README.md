# 2027년 1월 요일별 모의 POS 판매 이력

2026-12-03 기준 Odoo `convenience_demo`의 현재 POS 상품을 사용해 2027-01-01~2027-01-31 KST 모의 판매 이력을 생성합니다. Odoo의 실제 상품 판매·재고·발주 이력은 수정하지 않습니다.

## 재생성

Python 표준 라이브러리만 사용합니다.

```powershell
python data/mock_pos_sales/2027-01/generate_mock_pos_sales.py
```

`source_products_2026-12-03.csv`는 현재 Odoo POS 상품 720종과 2026-09-01~2026-12-02 기존 판매를 SKU별로 집계한 생성 입력 스냅샷입니다. 상품명·상품 코드·가격은 이 파일과 원본 Odoo 상태를 기준으로 합니다. `weekday_weights.csv`와 `generation_criteria_2027-01.json`에 생성 가정, 요일 가중치, 난수 시드, 기간, 시간대 프로필을 기록했습니다.

## 산출 파일

- `mock_pos_sales_2027-01_raw.csv`: 날짜×시간 버킷 모의 주문의 상품별 판매 행
- `mock_pos_sales_2027-01_daily.csv`: 720종×31일의 상품별 순판매량. 무판매일은 0
- `category_weekday_validation_2027-01.csv`: 수요 그룹별 예상·실제 요일 지수
- `validation_summary_2027-01.md`: 데이터 현황과 생성 후 검증 요약

주문 ID는 실제 영수증 번호가 아니라 한 날짜·한 시간의 합산 주문 ID입니다. 한 주문의 모든 상품 행은 같은 KST 판매 시각을 공유합니다. 반품은 생성하지 않습니다. 실제 POS 영수증 형식을 재현하거나 Odoo에 직접 적재하는 작업은 이 산출 범위에 포함하지 않습니다.
