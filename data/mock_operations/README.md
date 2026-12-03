# 편의점 모의 소비기한·청구·행사 데이터

이 폴더는 Odoo 20의 `convenience_demo`에 적용한 모의 운영 데이터와 재현용 설정입니다. 적용 날짜는 2026-12-03입니다.

## 데이터 구성

- `shelf_life_rules.csv`: 판매 가능 상품 720종 중 식품군 610종에 적용할 가정 소비기한 범위. Fresh Food 100종만 로트 추적하며, `PYA-` 로트로 기존 내부 재고를 나눕니다.
- `mock_invoice_scenarios.csv`: P00014(24개, 개당 950원, 입고 0개)를 기준으로 만든 중복·과다·단가 차이·미입고 청구 사례 6건. 초안의 출처에는 P00014를 기록하되 발주 품목의 청구 수량 집계는 건드리지 않습니다.
- `promotion_campaigns.csv`: 소비기한 임박, 음료, 과자, 냉동 상품에 적용한 기간형 할인 캠페인.
- `seed_mock_operations.py`: Odoo ORM으로 위 데이터를 반영하는 재현 스크립트. 기본 동작은 미리보기이며 `ERPILOT_MOCK_APPLY=1`과 `ERPILOT_MOCK_COMMIT=1`을 모두 지정해야 저장합니다.
- `applied_*.csv`, `seed_summary.json`: 실제 적용된 Odoo 레코드 ID와 수량·기간을 내보낸 결과입니다.

## 해석과 한계

실제 상품명·상품 코드·재고·발주를 기준으로 연결했지만, 소비기한은 공급사 라벨에서 읽은 값이 아닙니다. 제조사 표시가 없는 상품은 상품군별 모의 범위를 사용했고, Odoo 상품 마스터에는 범위 안에서 SKU 코드에 따라 고정된 하루 수를 넣었습니다. 실제 판매·폐기 전에 반드시 제품 포장에 표시된 날짜를 따라야 합니다.

청구 문서는 Odoo의 **매입 청구서 초안**입니다. 모든 청구서에는 `MOCK-EINV-` 번호, 가짜 사업자 식별자, 모의 문서 고지를 기록합니다. 전표를 발행·전송·게시하지 않으며 실제 세금계산서가 아닙니다. 공급업체 청구번호 중복 사례를 위해 같은 참조 번호를 의도적으로 두 번 사용합니다. 발주 출처 `P00014`와 상품·수량으로 대조할 수 있지만, Odoo의 기존 발주서 청구 수량을 바꾸지 않도록 매입명세 행의 PO 직접 연결은 생략합니다.

행사는 별도 `[모의]` 가격표에만 만들고 POS 설정이나 현재 가격표에 연결하지 않습니다. 행사 가격표는 데모 확인용이며 실제 결제 가격에는 영향을 주지 않습니다.

신선 재고의 기존 내부 수량은 Odoo 재고 조정으로 로트별 분할하며, 상품별·위치별 수량 합계를 보존합니다. 고객 위치와 POS 판매 이력은 수정하지 않습니다. 과거 판매 시각 재생성도 하지 않습니다. 해당 DB의 POS 기록에는 이미 여러 시간대가 있어 첨부 명세의 이전 12시 단일 분포와 다릅니다.

데이터 모델은 Odoo의 [로트별 소비기한·FEFO](https://www.odoo.com/documentation/19.0/applications/inventory_and_mrp/inventory/product_management/product_tracking/expiration_dates.html), [매입 청구서](https://www.odoo.com/documentation/20.0/applications/finance/accounting/vendor_bills.html), [기간형 가격표 규칙](https://www.odoo.com/documentation/20.0/applications/sales/sales/products_prices/prices/pricing.html)를 따릅니다. 세금계산서의 가상 발급 정보와 실제 발급 여부를 혼동하지 않도록 날짜와 공급자·매입자 식별자도 가짜 값으로만 기록했습니다. 국세청은 작성일·발급일·전송일을 구분하므로 이 데모도 실제 발행·전송 상태를 만들지 않습니다([국세청 안내](https://nts.go.kr/nts/na/ntt/selectNttInfo.do?mi=&nttSn=1330702)).

## 적용 방법

Odoo 컨테이너에 이 폴더를 `/tmp/erpilot_mock_operations`로 복사하고, `seed_mock_operations.py`를 Odoo shell의 표준 입력에서 실행합니다. DB를 먼저 백업한 뒤, 연결 문자열은 `compose.restore.yaml`의 Odoo 환경변수를 사용합니다.

```powershell
docker cp data/mock_operations <odoo-container>:/tmp/erpilot_mock_operations
docker exec -e ERPILOT_MOCK_TARGET_DB=erpilot_demo -e ERPILOT_MOCK_AS_OF=2026-12-03 <odoo-container> sh -c 'odoo shell -d "$ERPILOT_MOCK_TARGET_DB" --no-http --db_host="$HOST" --db_user="$USER" --db_password="$PASSWORD"' < data/mock_operations/seed_mock_operations.py
```

처음에는 기본 미리보기만 확인합니다. 변경 사항을 저장하려면 실행 환경에 `ERPILOT_MOCK_APPLY=1`, `ERPILOT_MOCK_COMMIT=1`을 추가합니다. 이미 적용된 데이터베이스에는 버전 표식이 남아 재실행 시 중복 생성하지 않습니다. 스크립트는 `ERPILOT_MOCK_TARGET_DB` 값과 실제 연결된 데이터베이스가 다르면 중단합니다.

운영 중인 DB에 적용하기 전에 팀 공유 복원본 등으로 데이터와 가격표를 검토하세요. 이 스크립트는 재고 추적을 위해 Odoo의 표준 재고 조정을 기록합니다.
