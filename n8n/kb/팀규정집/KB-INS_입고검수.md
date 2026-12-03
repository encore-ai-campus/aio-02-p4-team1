# 입고검수

- 문서 ID: KB-INS
- 버전: team-c729463
- 시행일: 2026-12-03
- 원본: PYEON-AI-JUMP/knowledge_base/03_inventory/입고검수.md

> 팀 저장소 규정집에서 scripts/convert_team_kb.py 로 변환한 생성물이다. 이 파일을 고치지 말고 팀 원본을 고친 뒤 다시 변환한다.


## 제1조 (입고 검수)

질문 예시: 주문보다 적게 도착했어.
1. 확정 구매 주문의 상품과 주문량을 확인합니다.
2. 도착한 상자를 실제로 세고 파손·누락을 확인합니다.
3. PO의 Receipt를 열거나 재고 앱에서 해당 입고를 엽니다.
4. 주문량이 아닌 실제 도착량을 입력합니다.
5. 부족·초과·파손 수량과 공급업체 확인 내용을 메모합니다.
6. Validate를 누른 뒤 일부 입고라면 Odoo 설정에 따라 Create Backorder를 선택해 잔량을 추적합니다.
7. 입고 완료 수량과 잔량을 점주에게 보고합니다.
실물로 도착하지 않은 수량을 재고로 기록하지 않습니다.


근거: https://www.odoo.com/documentation/20.0/applications/inventory_and_mrp/inventory/shipping_receiving/daily_operations/receipts_delivery_one_step.html
 · Process receipt
 · 20.0


## 제2조 (P00014 입고 차이 모의 사례)

테스트 예시 P00014: 주문 24개, 실제 입고 18개, 단가 950원입니다. 부족은 24-18=6개, 차액은 6×950=5,700원입니다. 모의 입력이며 실제 발주·청구 데이터가 아닙니다. 실제 문의에서는 Odoo 구매주문과 입고 기록을 조회합니다.


구분: 편AI점 가상 SOP 또는 모의 데이터
