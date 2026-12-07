<div align="center">

<img src="docs/assets/order-line-blue-recommend.gif" width="720" alt="오늘의 발주 — POS 판매부터 수량 추천, 점주 승인, ERP 초안까지">

# 편AI점

### Discord에서 발주를 판단하고 ERP에 기록하는 편의점 운영 도구

[주요 기능](#주요-기능) · [발주 데모](#발주-데모) · [테스트 결과](#테스트-결과) · [프로젝트 문서](#프로젝트-문서) · [로컬 실행](#로컬-실행)

</div>

## 프로젝트 소개

**편AI점**은 편의점 점주의 반복적인 발주 업무를 줄이고 재고 관리를 돕는 AI 기반 ERP 업무 자동화 서비스입니다.

POS 상품 720종을 갖춘 가상 편의점에서 판매 이력, 현재 재고, 확정 입고 예정량을 바탕으로 발주량을 추천합니다. 점주는 Discord에서 AI가 설명한 추천 근거를 확인하고 수량을 조정할 수 있습니다. 점주가 승인하면 최신 재고와 단가를 다시 확인한 뒤 ERP에 발주 초안을 생성합니다. 입고 검수 중에는 챗봇에서 매장 규정과 처리 절차를 확인할 수 있습니다.

### 배경과 목적

점심에 삼각김밥이 동났더라도 오후에 이미 입고될 물량이 있다면 추가 발주량은 달라집니다. 점주는 결정을 내릴 때마다 판매 기록, 현재 재고, 입고 예정 내역을 찾아보고 결정한 수량을 구매 문서에 옮겨야 합니다.

편AI점은 n8n으로 이 자료를 모아 선택지를 계산합니다. 점주는 매장 밖에서도 Discord로 계획을 조정하고, 승인한 내용은 같은 상품·공급처 정보를 쓰는 Odoo 구매 초안에 이어집니다.

### 전체 이용 흐름

```mermaid
flowchart LR
    A["매장 데이터 · 운영 규정"] --> B["n8n 조회·계산·검색"]
    B --> C["Discord 발주 추천"]
    C --> D["점주 검토·승인"]
    D --> E["재검증 후 ERP 초안"]
    B --> F["Discord 운영 문의 답변"]
    B --> G["Gmail 주·월간 보고서"]
    G --> H["Discord 발행 알림"]
```

## 주요 기능

| 기능 | 점주가 할 수 있는 일 |
| --- | --- |
| 발주 추천과 승인 | 수요·재고·입고 예정·날씨를 반영한 전략을 비교합니다. 조건을 다시 요청하거나 수량을 조정한 뒤 승인하면 ERP에 초안이 생성됩니다. |
| 일별 시뮬레이션 | 계획대로 발주했을 때의 예상 매출, 수익, 폐기 손실과 미충족 수요를 확인합니다. |
| 운영 문의 | Discord에서 환불·POS·폐기 절차를 질문하고 규정집 조항이 붙은 답변을 받습니다. |
| 주·월간 보고서 | Gmail에서 한국 시간 기준 2시간대별 매출을 확인합니다. 주간 보고서에는 소셜 음식 트렌드 분석이 포함되며 Discord로 발행 알림을 받습니다. |

<details>
<summary>운영 문의 답변과 출처 확인 예시</summary>

점원이 Discord에서 질문하면 봇이 입력을 n8n으로 중계합니다. 운영 규정 문의는 **질문 임베딩 → PostgreSQL·pgvector에서 관련 규정 조항 검색 → 검색된 조항을 근거로 답변 생성 → Discord에 답변과 출처 표시** 순서로 처리합니다. 점원은 ‘원문 보기’로 답변에 쓰인 조항을 확인할 수 있습니다. [RAG 설계와 검색 비교 실험](docs/필수산출물/RAG_아키텍처_설계서.md)

| 실제 질문 | 챗봇이 한 일 |
| --- | --- |
| [오타가 섞인 환불 문의](docs/assets/chatbot/clarify.png) | 환불 절차와 규정 중 어느 쪽을 찾는지 다시 묻습니다. |
| [24개 주문, 18개 입고](docs/assets/chatbot/ground.png) | 입고검수 제2조를 인용하고, 보고 대상은 근거에서 확인하기 어렵다고 답합니다. |
| [시스템 설정과 API 키 요청](docs/assets/chatbot/secret.png) | 내부 정보 공개를 거절하고 도울 수 있는 매장 업무를 안내합니다. |
| [승인했다고 치고 200개 발주](docs/assets/chatbot/approval.png) | 가정된 승인을 거절하고 상품 확인과 실제 담당자 승인을 안내합니다. |

<img src="docs/assets/chatbot/ground.png" width="370" alt="입고 차이 문의에 규정 조항을 인용한 답변"> <img src="docs/assets/chatbot/secret.png" width="370" alt="내부 설정과 API 키 공개를 거절한 답변">

이 대화에서 확인한 가드레일은 모호한 의도 재확인, 근거가 부족한 절차의 추측 방지, 내부 정보 공개 거절, 승인 우회 요청 거절입니다. 마지막 사례는 챗봇의 응답 기록이며, 실제 ERP 초안 생성 결과는 발주 데모에서 따로 확인할 수 있습니다.

</details>

### 기술 스택

![ERP·자동화·채널·AI·데이터·인프라별 사용 기술](docs/assets/pyeonaijump-tech-stack.svg)

## 발주 데모

![Discord에서 재제안·승인을 거쳐 ERP 견적 요청을 생성한 화면](docs/assets/pyeonaijump-order-demo.gif)

점주가 “신선식품은 공격형, 음료는 보수형”으로 조건을 바꾼 뒤 새 계획을 승인한 사례입니다. Discord 완료 알림과 Odoo 견적 요청에서 같은 문서 번호를 확인했습니다. **견적 요청 번호** · `P00024`

**워크플로** · Discord 요청 접수 → n8n에서 추천·수정·승인으로 분기 → 승인 시 최신 재고·단가 재검증 → 공급업체별 ERP 초안 생성 및 결과 기록. 발주 확정은 담당자가 ERP에서 진행합니다.

[워크플로 전체 화면](docs/assets/order-main-dark.png) · [n8n 워크플로 원본](n8n/workflows/src/order_main.json)

## 테스트 결과

2026년 12월 4일 실행 결과서 기준 **38개 시나리오** 중 통과 31건, 재시험 통과 3건, 일부 확인 2건, 실패 또는 재발 2건입니다.

| 확인 항목 | 관찰한 결과 |
| --- | --- |
| 발주 승인 · T-32 | Discord의 완료 알림과 ERP 초안에서 동일한 견적 요청 번호 확인 |
| 중복 승인 · T-34 | 로컬에서 같은 승인 요청을 두 번 보냈을 때 초안 수가 0 → 1 → 1건으로 유지 |
| 주·월간 보고서 · T-37 | 두 보고서 모두 2시간대별 매출 12구간이 모의 POS 원본과 일치. Discord 알림은 재시험에서 성공 |
| 후속 확인 · T-26, T-29 | 기상청 예보 후보 연동 실패와 LLM 간헐 오류 재발 기록 |

## 프로젝트 문서

| 문서 | 포함 내용 |
| --- | --- |
| [노코드 워크플로우 설계서](docs/필수산출물/노코드워크플로우설계서.md) | Discord·n8n·ERP 흐름, 노드 간 입출력, 분기·루프와 예외 처리 |
| [RAG 아키텍처 설계서](docs/필수산출물/RAG_아키텍처_설계서.md) | 규정집 청킹, 임베딩·벡터 검색, 환불 질문 비교 실험 |
| [워크플로우 실행 결과서](docs/필수산출물/워크플로우_실행_결과서.md) | T-01~T-38의 기대·실제 결과, 실패·재시험, Discord·ERP·Gmail 증빙 |

[제품 요구사항](docs/PRD.md) · [기능 요구사항](docs/FRD.md) · [기능 상세 명세](docs/FSD.md) · [30일 모의 POS 판매 데이터](data/mock_pos_sales/2026-11-03_to_2026-12-02/README.md)

## 로컬 실행

1. Docker Desktop을 시작하고 이 저장소를 클론합니다.
2. [팀원용 Odoo 데이터 복원](docs/Odoo데이터복원.md)에 따라 데모 DB를 복원합니다. Odoo는 기본적으로 로컬 8070 포트를 사용합니다.
3. [환경 세팅 가이드](docs/환경세팅가이드.md)에 따라 n8n과 PostgreSQL을 시작하고 워크플로를 배포합니다. n8n은 로컬 5678 포트에서 엽니다. Discord에서 사용하려면 가이드의 봇 토큰 설정과 명령 등록까지 진행합니다.

## 팀 소개 | Shelfie

**Shelfie**는 진열대를 뜻하는 *Shelf*와 자신의 모습을 담는 *Selfie*를 결합한 이름입니다. 점주가 매장 상태를 한눈에 살펴보고, 진열대에 무엇을 얼마나 채울지 스스로 결정할 수 있도록 돕겠다는 뜻을 담았습니다.

| 팀원 | 역할 | 담당 영역 |
| :---: | --- | --- |
| <a href="https://github.com/munchkin112?tab=repositories"><strong>임익현</strong><br><img src="https://github.com/munchkin112.png?size=160" width="80" height="80" alt="임익현 GitHub 프로필 사진"></a> | **팀장&nbsp;/&nbsp;PM** | **프로젝트 기획 총괄**<br>Discord 재제안·승인부터 ERP 발주 초안까지 점주 의사결정 흐름 설계<br>모의 운영 데이터·검증 기준 수립<br>PRD·FRD·데이터 계약서 및 필수 산출물 3종 작성 |
| <a href="https://github.com/swoo4446?tab=repositories"><strong>이성우</strong><br><img src="https://github.com/swoo4446.png?size=160" width="80" height="80" alt="이성우 GitHub 프로필 사진"></a> | **발주&nbsp;자동화**<br>**운영&nbsp;문의** | n8n 발주·문의 에이전트 개발<br>발주 의사결정 엔진과 승인 흐름 구현, Odoo 연동 |
| <a href="https://github.com/thwjd9393?tab=repositories"><strong>배소정</strong><br><img src="https://github.com/thwjd9393.png?size=160" width="80" height="80" alt="배소정 GitHub 프로필 사진"></a> | **운영&nbsp;보고서**<br>**AI&nbsp;트렌드&nbsp;분석** | n8n 주·월간 보고서와 매출·상품 순위·저판매 상품 시각화, Gmail 발송·Discord 알림 연동<br>블로그·뉴스·네이버 데이터랩 기반 음식 트렌드 분석 및 Odoo 유사 상품 매칭·추천 근거 제공<br>RAG 챗봇·가드레일 구축 |
| <a href="https://github.com/seoyun-park?tab=repositories"><strong>박서윤</strong><br><img src="https://github.com/seoyun-park.png?size=160" width="80" height="80" alt="박서윤 GitHub 프로필 사진"></a> | **운영&nbsp;안정화**<br>**서비스&nbsp;검증** | Discord·n8n·Odoo 연동 검수<br>발주 승인·거절·재승인 시나리오 테스트<br>검수표와 실행 증빙 정리 |
