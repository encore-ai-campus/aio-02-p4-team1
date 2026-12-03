# 소비기한 및 폐기

- 문서 ID: KB-EXP
- 버전: team-c729463
- 시행일: 2026-12-03
- 원본: PYEON-AI-JUMP/knowledge_base/03_inventory/소비기한_및_폐기.md

> 팀 저장소 규정집에서 scripts/convert_team_kb.py 로 변환한 생성물이다. 이 파일을 고치지 말고 팀 원본을 고친 뒤 다시 변환한다.


## 제1조 (소비기한 경과 식품 대응)

적용 대상 영업자는 소비기한이 지난 식품을 판매 목적으로 운반·진열·보관하거나 판매하지 않습니다. 발견 즉시 판매대에서 분리하고 점주에게 알립니다. 상품명, 실물 수량, 소비기한, 발견 시각을 기록합니다. 할인율·임박 상품 판매 종료 시각은 브랜드·점포 규정이 필요하므로 임의로 정하지 않습니다. 적용 영업 유형과 최신 법령 원문을 확인합니다.


근거: https://www.law.go.kr/LSW/flDownload.do?bylClsCd=110201&flSeq=168926865&gubun=
 · 식품위생법 시행규칙 별표 17
 · 2026-09-01


## 제2조 (Odoo 재고 폐기 기록)

Inventory → Operations → Scrap → New → 정확한 상품 선택 → 실제 폐기 수량 입력 → 필요하면 로트 번호 확인 → 위치 확인 → 점주 승인 후 Confirm → Moves History에서 기록 확인. 이 절차는 Odoo 재고 수량에 폐기를 기록합니다.


근거: https://www.odoo.com/documentation/20.0/applications/inventory_and_mrp/inventory/warehouses_storage/inventory_management/scrap_inventory.html
 · Scrap from stock
 · 20.0
