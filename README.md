# ERPilot

Odoo와 n8n으로 가상 편의점의 판매·재고·발주 업무를 자동화하는 팀 프로젝트입니다.

- [PRD v1.0](docs/PRD.md)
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
