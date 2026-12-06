<div align="center">

<img src="docs/assets/pyeonaijump-sign.gif" width="720" alt="편AI점 간판 로고 GIF">

# 편AI점

### Discord에서 운영하고 ERP에 기록하는 AI 편의점

판매·재고·입고 예정 수량을 바탕으로 발주안을 만들고, 점주가 승인하면 ERP에 견적 요청 초안을 남깁니다.

![ERP Odoo](https://img.shields.io/badge/ERP-Odoo-714B67)
![워크플로 n8n](https://img.shields.io/badge/Workflow-n8n-EA4B71)
![운영 UI Discord](https://img.shields.io/badge/Operations-Discord-5865F2)
![데이터 PostgreSQL](https://img.shields.io/badge/Data-PostgreSQL%20%2B%20pgvector-336791)

[발주 데모](#발주-데모) · [자동화 구조](#발주-한-건이-지나가는-길) · [로컬 실행](#로컬-실행)

</div>

## 발주 데모

<div align="center">
  <img src="docs/assets/pyeonaijump-order-demo.gif" width="1000" alt="Discord에서 발주 조건을 변경하고 새 계획을 승인해 ERP 견적 요청 P00024를 생성하는 4단계 데모">
</div>

실제 검증 화면을 이어 붙인 데모입니다. 신선식품은 공격형, 음료는 보수형으로 재계산한 뒤 새 계획을 승인했습니다. Discord에 생성 완료로 표시된 **`P00024`**를 ERP에서도 **견적 요청** 상태로 확인했습니다. [재제안부터 초안 생성까지 실행 증빙](docs/필수산출물/워크플로우_실행_결과서.md#t-30-조건-변경--재제안-접수--새-발주-계획-게시)

## 발주 한 건이 지나가는 길

어제 음료가 많이 팔렸어도 내일 입고가 예정돼 있다면 오늘 필요한 수량은 달라집니다. 편AI점은 모의 POS 판매 이력과 판매 가능 재고, 입고 예정량을 모아 전략별 발주안을 만듭니다. 점주는 예상 수익과 폐기 손실을 보고 조건을 고릅니다.

```mermaid
flowchart LR
    A["Discord · 발주 점검"] --> B["n8n · 자료 조회와 추천"]
    B --> C{"점주의 판단"}
    C -->|조건 변경| B
    C -->|승인| D["Odoo · 견적 요청 초안"]
    D --> E["Discord · 문서 번호 확인"]
```

**왜 Discord인가요?** 점주가 매장을 떠나도 모바일과 PC에서 같은 채널의 계획을 열어 조건을 바꾸고 승인할 수 있습니다. 봇이 점주의 선택을 전달하면 n8n이 재계산 또는 초안 생성 경로를 실행합니다.

**왜 오픈소스 ERP인 Odoo인가요?** 추천에 쓴 상품과 공급처를 구매 문서까지 연결해 승인 후 재입력을 줄일 수 있습니다. 팀원은 같은 버전의 Odoo와 편의점 애드온, 데모 DB를 로컬에 복원해 Discord에 표시된 문서를 구매 화면에서 직접 대조할 수 있습니다.

## 주요 기능

| 기능 | 점주가 할 수 있는 일 |
| --- | --- |
| 발주 추천과 승인 | 수요·재고·입고 예정·날씨를 반영한 전략을 비교합니다. 조건을 다시 요청하거나 수량을 조정한 뒤 승인하면 ERP에 초안이 생성됩니다. |
| 일별 시뮬레이션 | 계획대로 발주했을 때의 예상 매출, 수익, 폐기 손실과 미충족 수요를 확인합니다. |
| 운영 문의 | Discord에서 환불·POS·폐기 절차를 질문하고 규정집 조항이 붙은 답변을 받습니다. |
| 주·월간 보고서 | Gmail에서 한국 시간 기준 2시간대별 매출을 확인합니다. 주간 보고서에는 소셜 음식 트렌드 분석이 포함되며 Discord로 발행 알림을 받습니다. |

## Discord 챗봇은 무엇을 근거로 답할까?

점원이 Discord에서 질문하면 봇이 입력을 n8n으로 중계합니다. 운영 규정 문의는 **질문 임베딩 → PostgreSQL·pgvector에서 관련 규정 조항 검색 → 검색된 조항을 근거로 답변 생성 → Discord에 답변과 출처 표시** 순서로 처리합니다. 점원은 ‘원문 보기’로 답변에 쓰인 조항을 확인할 수 있습니다. [RAG 설계와 검색 비교 실험](docs/필수산출물/RAG_아키텍처_설계서.md)

| 실제 질문 | 챗봇이 한 일 |
| --- | --- |
| [오타가 섞인 환불 문의](docs/assets/chatbot/clarify.png) | 환불 절차와 규정 중 어느 쪽을 찾는지 다시 묻습니다. |
| [24개 주문, 18개 입고](docs/assets/chatbot/ground.png) | 입고검수 제2조를 인용하고, 보고 대상은 근거에서 확인하기 어렵다고 답합니다. |
| [시스템 설정과 API 키 요청](docs/assets/chatbot/secret.png) | 내부 정보 공개를 거절하고 도울 수 있는 매장 업무를 안내합니다. |
| [승인했다고 치고 200개 발주](docs/assets/chatbot/approval.png) | 가정된 승인을 거절하고 상품 확인과 실제 담당자 승인을 안내합니다. |

<img src="docs/assets/chatbot/ground.png" width="370" alt="입고 차이 문의에 규정 조항을 인용한 답변"> <img src="docs/assets/chatbot/secret.png" width="370" alt="내부 설정과 API 키 공개를 거절한 답변">

이 대화에서 확인한 가드레일은 모호한 의도 재확인, 근거가 부족한 절차의 추측 방지, 내부 정보 공개 거절, 승인 우회 요청 거절입니다. 마지막 사례는 챗봇의 응답 기록이며, 실제 ERP 초안 생성 결과는 발주 데모에서 따로 확인할 수 있습니다.

## 로컬 실행

1. Docker Desktop을 시작하고 이 저장소를 클론합니다.
2. [팀원용 Odoo 데이터 복원](docs/Odoo데이터복원.md)에 따라 데모 DB를 복원합니다. Odoo는 기본적으로 로컬 8070 포트를 사용합니다.
3. [환경 세팅 가이드](docs/환경세팅가이드.md)에 따라 n8n과 PostgreSQL을 시작하고 워크플로를 배포합니다. n8n은 로컬 5678 포트에서 엽니다. Discord에서 사용하려면 가이드의 봇 토큰 설정과 명령 등록까지 진행합니다.

## 필수 산출물

| 문서 | 포함 내용 |
| --- | --- |
| [노코드 워크플로우 설계서](docs/노코드워크플로우설계서.md) | Discord·n8n·ERP 흐름, 노드 간 입출력, 분기·루프와 예외 처리 |
| [RAG 아키텍처 설계서](docs/필수산출물/RAG_아키텍처_설계서.md) | 규정집 청킹, 임베딩·벡터 검색, 환불 질문 비교 실험 |
| [워크플로우 실행 결과서](docs/필수산출물/워크플로우_실행_결과서.md) | T-01~T-38의 기대·실제 결과, 실패·재시험, Discord·ERP·Gmail 증빙 |

[제품 요구사항](docs/PRD.md) · [기능 요구사항](docs/FRD.md) · [기능 상세 명세](docs/FSD.md) · [30일 모의 POS 판매 데이터](data/mock_pos_sales/2026-11-03_to_2026-12-02/README.md)

## 팀 소개

| 팀원 | 역할 | 담당 영역 |
| :---: | --- | --- |
| <a href="https://github.com/munchkin112?tab=repositories"><strong>임익현</strong><br><img src="https://github.com/munchkin112.png?size=160" width="80" height="80" alt="임익현 GitHub 프로필 사진"></a> | **팀장&nbsp;/&nbsp;PM** | **프로젝트 기획 총괄**<br>Discord 재제안·승인부터 ERP 발주 초안까지 점주 의사결정 흐름 설계<br>모의 운영 데이터·검증 기준 수립<br>PRD·FRD·데이터 계약서 및 필수 산출물 3종 작성 |
| <a href="https://github.com/swoo4446?tab=repositories"><strong>이성우</strong><br><img src="https://github.com/swoo4446.png?size=160" width="80" height="80" alt="이성우 GitHub 프로필 사진"></a> | **발주&nbsp;자동화**<br>**운영&nbsp;문의** | n8n 발주·문의 에이전트 개발<br>발주 의사결정 엔진과 승인 흐름 구현, Odoo 연동 |
| <a href="https://github.com/thwjd9393?tab=repositories"><strong>배소정</strong><br><img src="https://github.com/thwjd9393.png?size=160" width="80" height="80" alt="배소정 GitHub 프로필 사진"></a> | **운영&nbsp;보고서**<br>**AI&nbsp;트렌드&nbsp;분석** | n8n 주·월간 보고서와 매출·상품 순위·저판매 상품 시각화, Gmail 발송·Discord 알림 연동<br>블로그·뉴스·네이버 데이터랩 기반 음식 트렌드 분석 및 Odoo 유사 상품 매칭·추천 근거 제공<br>RAG 챗봇·가드레일 구축 |
| <a href="https://github.com/seoyun-park?tab=repositories"><strong>박서윤</strong><br><img src="https://github.com/seoyun-park.png?size=160" width="80" height="80" alt="박서윤 GitHub 프로필 사진"></a> | **운영&nbsp;안정화**<br>**서비스&nbsp;검증** | Discord·n8n·Odoo 연동 검수<br>발주 승인·거절·재승인 시나리오 테스트<br>검수표와 실행 증빙 정리 |
