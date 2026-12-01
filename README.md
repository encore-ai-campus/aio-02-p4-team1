# ERPilot

Odoo와 n8n으로 가상 편의점의 판매·재고·발주 업무를 자동화하는 팀 프로젝트입니다.

- [PRD v1.0](docs/PRD.md)
- [구현 순서와 현재 상태](docs/implementation.md)
- [n8n 발주·입고 차이 점검 데모](workflows/n8n-purchase-order-demo.json)
- [Odoo 운영 대시보드 애드온](addons/store_overview)
- [발주 추천 계산 모듈](src/recommendation.mjs)

입고 점검 데모는 n8n에서 JSON으로 가져올 수 있습니다. 데모는 요청 본문을 계산합니다. 연동 자격 증명은 각자 실행 환경에서 설정합니다.
