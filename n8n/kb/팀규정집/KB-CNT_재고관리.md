# 재고관리

- 문서 ID: KB-CNT
- 버전: team-c729463
- 시행일: 2026-12-03
- 원본: PYEON-AI-JUMP/knowledge_base/03_inventory/재고관리.md

> 팀 저장소 규정집에서 scripts/convert_team_kb.py 로 변환한 생성물이다. 이 파일을 고치지 말고 팀 원본을 고친 뒤 다시 변환한다.


## 제1조 (실물 재고 조사와 조정)

질문 예시: 실제 수량이 Odoo 재고와 다른데 어떻게 해?
1. 재고(Inventory) → 작업(Operations) → 실물 재고(Physical Inventory)로 이동합니다.
2. 정확한 상품 코드나 이름으로 품목을 찾습니다.
3. 진열대와 보관 장소의 실물을 직접 셉니다.
4. 실제 수량을 Counted에 입력하고 Difference를 확인합니다.
5. 저장한 뒤 조정 사유와 조사일을 기록합니다.
6. 편AI점 모의 통제 규칙에 따라 점주가 확인한 뒤 Apply 또는 Apply All을 적용합니다.
7. 확인창에서 수량 업데이트(Update Quantities)를 누르고 이동 이력을 확인합니다.
시스템 수량을 실물 확인 없이 덮어쓰지 않습니다. 점주 승인 후 적용은 가상 매장 통제 절차이며 실제 권한 설정은 별도입니다.


근거: https://www.odoo.com/documentation/20.0/applications/inventory_and_mrp/inventory/management/inventory_adjustments.html
 · Physical Inventory; Apply adjusted count
 · 20.0
