# ERPilot

Odoo와 n8n으로 가상 편의점의 판매·재고·발주 업무를 자동화하는 팀 프로젝트입니다.

- [PRD v1.3](docs/PRD.md)
- [구현 순서와 현재 상태](docs/implementation.md)
- [n8n 발주·입고 차이 점검 데모](workflows/n8n-purchase-order-demo.json)
- [Odoo 운영 대시보드 애드온](addons/store_overview)
- [발주 추천 계산 모듈](src/recommendation.mjs)

입고 점검 데모는 n8n에서 JSON으로 가져올 수 있습니다. 데모는 요청 본문을 계산합니다. 연동 자격 증명은 각자 실행 환경에서 설정합니다.

## 모의 판매 데이터로 발주 추천 실행

```powershell
node src/demo.mjs 2026-12-01
node src/demo.mjs 2026-12-01 --raw
```

기준일 직전 완료된 3개 달을 대상으로 30종의 상품별 일별 판매, 반품, 취소 및 급증·급감·품절 사례를 재현합니다. 기본 출력은 월별 집계와 발주 추천이며, --raw는 모의 판매 원본과 상품별 재고·발주 정책을 출력합니다. 재고는 모의 스냅샷이며 Odoo 반영은 다음 단계입니다.

### Odoo와 n8n 연결

Odoo 20 데모 DB에 애드온을 설치하고 모의 판매 원본 JSON을 Odoo 컨테이너의 /tmp/erpilot-sales.json으로 복사한 뒤, Odoo shell에 scripts/seed_odoo.py를 전달합니다. 시드는 데모 점주 계정의 기본 회사별 스냅샷을 교체합니다.

node scripts/build-workflow.mjs로 가져오기 JSON을 다시 만들 수 있습니다. Odoo 웹과 n8n을 전용 Docker 네트워크에 연결하고, HTTP 노드에 erpilot_sales 범위의 Odoo Bearer 키를 Header Auth 자격 증명으로 선택합니다. 다른 환경에서는 HTTP 노드 URL과 X-Odoo-Database를 조정합니다. 상품과 재고는 모의 값입니다.

### 실재고 추천과 담당자 승인

- 추천 워크플로는 모의 판매 이력과 Odoo의 판매 가능 재고, 필요 기간 내 확정 발주 미입고 수량, 공급업체 단가를 결합합니다. 상품은 한글 이름이 유일하게 일치하는 경우에만 연결합니다. 매핑이나 단가가 불명확한 품목은 검토 대상으로 반환합니다.
- 발주 추천 수량이 양수일 때 추천 결과의 approvalToken과 recommendation.quantity를 승인 워크플로의 담당자 승인 입력 노드에 넣고 decision을 APPROVE로 설정한 후 수동 실행합니다. 승인 워크플로는 발주 권한이 있는 담당자만 편집·실행할 수 있는 n8n 프로젝트에 배치합니다. 이 흐름은 한 번에 한 상품을 승인합니다.
- 승인 워크플로는 별도의 erpilot_approval 범위 키를 사용합니다. Odoo는 서명과 만료 시간, 최신 재고·단가·판매 이력 및 추천 수량을 검증하고, 상품별 동시 요청을 직렬화합니다. 같은 승인 토큰을 재실행하면 기존 주문 ID를 반환합니다.
- 승인 입력은 실행 후 비워 두고 토큰은 공유하지 않습니다. n8n Form과 일괄 승인, 상품별 명시적 SKU 매핑은 후속 범위입니다.

### POS 과거 판매 이력

PRD v1.3에 맞춰 실제 판매 상품을 바탕으로 한 30개 상품명과 CVS 품목 코드를 사용합니다. scripts/seed_pos_history.py는 편의점 데모 DB에서 기존 6개 상품을 제자리에서 연결하고 나머지 상품을 추가합니다. 완료된 과거 판매와 반품을 날짜별 POS 이력으로 가져오며, 현재 재고나 회계에 과거 거래를 다시 반영하지 않습니다. 기존 결제 거래는 별도 POS에 보관합니다. n8n 추천은 현재 같은 원본으로 갱신한 스냅샷을 사용합니다.
