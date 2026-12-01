# 편AI점 데이터 계약서 v0.4

**PM 결정 반영본 · 기술 명세 검토용** · 2026-12-01 · 로컬 소스 3e78c7d

## 1. 데이터 계약서 개요

팀원 A(Odoo·모의 데이터), B(계산), C(AI·RAG), D(n8n·승인)가 같은 식별자와 시험 입력으로 병렬 개발하기 위한 경계 명세다. CONFIRMED는 요구사항, VERIFIED는 파일에서 확인한 동작, PROPOSED는 신규 전달 형식, UNDECIDED는 미결정, CONFLICT는 요구사항과 구현의 차이를 뜻한다. VERIFIED는 운영 환경에서 실행에 성공했다는 뜻을 포함하지 않는다.

### PM 결정 기록 · CONFIRMED

| 결정 | 적용 경계 | 인수 기준 |
|---|---|---|
| ① 승인 만료 | DC-05 Form 제출과 DC-06 Odoo 신규 쓰기 직전에 서버가 같은 만료 시각을 검사한다. 요청 발급 시각부터 30분이다. | 09:00 발급 → 09:29:59 제출 → 09:30:00 초안 생성 시도는 차단한다. 이미 생성된 주문을 재조회하면 기존 번호만 반환한다. |
| ② 수정·일괄 승인 | 서버가 수정 수량의 최소량·묶음·최신 재고·단가를 검증하고 최종 목록과 금액을 제시한다. 점주가 한 번 승인하면 공급업체별로 초안을 한 건씩 만들고 주문 번호를 기록한다. | 30개를 24개로 수정하고 단가가 950원이면 화면과 초안 모두 22,800원이다. 승인 후 수량·금액 변경 시 재승인한다. 재전송이나 일부 업체 실패로 기존 초안을 중복 생성하지 않는다. |
| ③ 품절 이력 | DC-01에서 평가 기간의 품절 여부를 세 값으로 전달한다. DC-02에서 true와 null은 담당자 검토, false는 다른 추천 조건을 충족할 때만 계산한다. | 판매 0건으로 품절을 추론하지 않는다. MVP에서는 같은 평가 기간에 true·false·null을 명시한 시험 상품으로 세 경로를 시연한다. |
| ④ 승인자 인증 | 단일 점포의 지정 승인자 1명만 Form을 조회·제출한다. 서버에서 신원을 확인하는 기존 로그인이 있으면 재사용하고, 없으면 HTTPS로 보호한 담당자 전용 계정을 사용한다. | 복사한 링크로 접근한 미인증 사용자와 권한 없는 사용자는 조회·승인 모두 차단된다. 승인 이력에서 요청·버전·담당자·처리 시각을 확인할 수 있다. |
| ⑤ 공급업체별 중복 발주 방지 | 같은 점포에서 승인된 최종 목록 한 버전 × 공급업체당 초안 한 건이다. Odoo가 같은 키의 요청을 직렬화하고 기존 주문 확인과 신규 생성을 한 트랜잭션에서 처리한다. | 동시에 두 번 승인하거나 저장 직후 응답을 잃어도 같은 주문 번호가 돌아온다. A업체 성공 후 B업체에서 실패하면 A의 번호를 보존하고 B의 기존 초안부터 확인한다. |
| ⑥ 실점포 품절 이력의 MVP 범위 | 상품별 평가 기간과 품절 이력을 입력받아 판정한다. 가상 점포 데이터로 세 상태를 시연하며 실점포 원장 연동은 후속 범위다. | 기간 전체에 품절이 없음을 확인한 경우만 false다. 기간 일부가 비고 확인된 품절도 없으면 null, 기간 안에 품절 기록이 하나라도 있으면 true다. true·null 모두 일괄 승인에서 제외한다. |
| ⑦ POS·점포·DB 매핑 | 데모 DB 한 개, 회사 한 곳, POS 한 대의 실제 대응값을 확인해 고정한다. 추천 조회와 초안 쓰기는 같은 DB·회사를 사용한다. | POS가 0개 또는 복수이거나 읽기·쓰기 대상이 다르면 전체 실행을 중단한다. |
| ⑧ 판매 이력 완전성 | 모의 판매 원본과 Odoo를 상품·월별로 대조한다. 30일 이상 관찰했고 직전 두 완료 월의 판매·반품 자료가 모두 확인된 상품만 계산한다. | 확인된 무거래일은 판매 0이다. 수집 여부가 불명확하거나 반품 자료가 누락되면 해당 상품만 검토한다. 품절 여부는 별도로 판정한다. |
| ⑨ 공급업체·발주 단위 | 유효한 공급 조건이 정확히 한 행인 상품만 자동 추천한다. 묶음은 상품별 Mock 설정, 최소량은 상품 정책과 공급업체 최소량 중 큰 값이다. | 같은 업체의 유효 조건이 두 행이어도 자동 선택하지 않는다. 조건 0행·복수 행 또는 묶음 미확인 시 해당 상품만 검토한다. |

①~⑥은 기존 PM 결정이며 ⑦~⑨는 v0.4에서 확정했다. 실제 데모 환경값과 실행 결과는 개발 시 확인한다.

## 2. 분석 대상 및 확인 근거

| 기준 | 확인 범위 |
|---|---|
| docs/PRD.md §1~5, docs/FRD.md FR-01~10, §5~10 | 저장소 문서와 outputs의 대응 문서가 각각 동일한 해시. 버전 없는 최신 작업본 사용 |
| outputs/편AI점_워크플로우_설계서.md §2~7 | 수동 실행과 목표 자동화 경로, API, 상태, 테스트 구분 |
| addons/store_overview/replenishment.py, read_pos_sales·snapshot·live_inventory·approved_draft | POS 조회 범위, 공급 조건, 토큰 생성, 재검증·잠금·초안 반환 |
| src/mock-sales.mjs, generateMockSales·summarizeMockSales / src/recommendation.mjs, recommend | CVS 코드 30종, 일별 모의행, 반품, 월별 집계, 발주량 산식 |
| scripts/build-workflow.mjs 및 workflows/odoo-recommendation.json, odoo-discord-recommendation.json, odoo-approval.json | 수동 트리거, 단건 HTTP 응답을 상품별 n8n item으로 변환, 알림과 승인 입력 |
| workflows/n8n-purchase-order-demo.json, 입력 검증 및 차이 계산 | 입고 웹훅 필드와 HTTP 200/400 응답. 실물 입고는 미조회 |
| compose.restore.yaml:3·16, addons/store_overview/__manifest__.py | 복원 설정 PostgreSQL 17·Odoo 20.0, 애드온 선언 의존성 purchase_stock·website. 코드에서 POS 모델 참조 |
| FRD §8.4, 저장소의 워크플로 JSON 4개 | Data Table 6종은 구성안. 제공 JSON에는 해당 저장 노드가 없다. 실제 테이블·제약조건·승인 Form·pgvector 인덱스는 미확인 |

Docker CLI를 현재 작업 환경에서 찾지 못했다. 실행 중인 Odoo 버전, 설치 모듈 목록, 필드 메타데이터, 실제 레코드와 n8n 배포 상태는 UNDECIDED다. 아래 매핑은 소스에서 참조한 이름으로 한정한다.

## 3. 전체 데이터 전달 구조

A → **DC-01** → B → **DC-02** → C. C는 **DC-03**에서 규정 조항을 받아 **DC-04**로 검증 결과를 D에게 넘긴다. D는 DC-02의 수량과 DC-04의 설명을 묶어 Discord로 알리고 n8n Form으로 **DC-05**를 받는다. 승인된 최신 내역만 **DC-06**으로 A의 초안 생성 API에 전달한다. 판매·입고는 별도 **DC-07**, 모든 단계의 실패·처리 기록은 **DC-08**을 사용한다.

**CONFIRMED 운영 조건.** 단일 점포 30종, 최근 3개월 판매 이력, POS 우선. 판매 생성은 5분 주기와 수동, 발주 점검은 한국시간 매일 09시. 입고 점검은 검수 등록 이벤트에서 시작한다. 승인 후에는 초안까지만 생성한다. 실제 확정 발주·검수는 별도 절차다.

## 4. 공통 데이터 규칙

- **PROPOSED** 내부 필드는 snake_case다. 기존 HTTP JSON은 현재 철자를 유지하고 경계에서 변환한다. 표는 점으로 중첩 필드, []로 배열 원소를 나타낸다. n8n 단건은 `[{json: 객체}]`, N개 상품은 N개 item이다. 배치 승인·검색 결과는 한 item의 배열 필드로 전달한다.
- 날짜는 YYYY-MM-DD, 월은 YYYY-MM, 영업일 경계는 Asia/Seoul. 시각은 시간대가 포함된 ISO 8601 문자열. 수량은 개, 발주 수량과 묶음은 정수, 원천 재고·환산 수량과 일평균은 유한 실수 허용. 예시 금액은 KRW, 비율은 백분율(30 = 30%). 다른 통화와의 합산은 미정.
- 0은 확인한 수치, null은 명시적 미확인, []는 성공했으나 결과 없음이다. 필수 필드 누락·잘못된 타입은 전달 오류다. 조회 실패는 DC-08로 기록하며 빈 배열이나 0으로 변환하지 않는다.
- **CONFIRMED SSOT** 상품·판매·재고·발주·입고는 Odoo, 추천·승인·실행 기록은 n8n Data Table, 규정 원문은 운영 매뉴얼, 검색 색인은 pgvector. VERIFIED 현재 묶음 등 일부 정책은 Mock 스냅샷을 사용한다. AI에는 수량·단가 변경 및 ERP 쓰기 권한을 주지 않는다.

| 식별자 (PROPOSED 내부 이름) | 타입·생성 주체 | 범위·수명 |
|---|---|---|
| product_id | string, A가 Odoo default_code에 대응 | 상품 수명 동안 유지. Odoo 숫자 PK와 별도 |
| supplier_id | integer, Odoo 거래처 ID | 회사·DB 안의 공급업체 |
| store_id | string, A/D가 환경별 매핑 | 지정 DB·회사·POS 한 조합에 고정. 실제 대응값은 환경 확인 후 기록 |
| batch_id | string, D가 추천 실행 시 발급 | 추천부터 업체별 초안 확인까지 유지 |
| event_id | string, 이벤트 생산자 | 판매·입고 사건마다 하나. 재전송 시 유지 |
| approval_request_id | string, D | 승인 내역 한 버전. 재승인 시 새 요청 |
| revision | integer ≥1, D | 같은 배치에서 내역 수정 시 증가 |
| idempotency_key | string, 쓰기 호출자 | 배치·승인 버전·공급업체별 논리적 실행에 고정. 동일 재시도에 재사용 |

이름만으로 중복 방지가 보장되지는 않는다. Odoo 기존 경로는 회사·상품 잠금과 기존 주문 조회를 사용한다. Data Table에 대한 원자적 선점·고유 제약은 미검증이다. 동시성 시험 전 자동 쓰기 활성화 조건은 FRD §8.5를 따른다.

## 5. 데이터 계약별 상세 정의

이 절의 표와 7절 JSON은 **PROPOSED 내부 경계**다. 현재 HTTP 페이로드와의 차이는 각 계약 하단에 명시했다. 정상·예외는 구별되는 메시지 유형이며 공통 장애 형식은 DC-08이다. 예시 ID와 수치는 모두 모의 값이다.

### DC-01 · ERP 조회 · v0.4

FR-01·03·04 / WF-02. A → B. 09시 또는 수동 조회 성공 시 Odoo 응답을 상품별 한 행으로 정규화한다. SSOT는 Odoo, 묶음 정책은 기존 Mock 설정이다.

| 필드명 | 타입 | 필수 여부 | Nullable | 의미 | 단위·허용값 | 데이터 출처 | 예시 | 누락·오류 시 처리 |
|---|---|---|---|---|---|---|---|---|
| product_id | string | 예 | 아니오 | 상품 코드 | 점포 내 유일 | 상품 | CVS-001 | 검토 |
| store_id | string | 예 | 아니오 | 점포 | 매핑값 | 환경 | S1 | 중단 |
| batch_id | string | 예 | 아니오 | 추천 실행 | 고유 ID | D | B1 | 중단 |
| months | array | 예 | 아니오 | 직전 완료 월 집계 | 최근순 최대 3개 | POS | 7절 | 부족 시 검토 |
| months[].month | string | 예 | 아니오 | 판매 월 | YYYY-MM | POS 일자 | 2026-11 | 검토 |
| months[].net_sales | number | 예 | 아니오 | 완료 판매−반품 | 개 | POS | 450 | 검토 |
| sales_reconciled | boolean | 예 | 예 | 직전 두 완료 월의 상품별 판매·반품 대조 결과 | true 일치 / false 불일치 / null 미확인 | 모의 원본·Odoo POS | true | false·null이면 해당 상품 검토 |
| history_days | integer | 예 | 예 | 거래 유무와 무관한 확인된 관찰 일수 | 일 | 이력 자료 | 90 | 미확인 검토 |
| stockout_period_start | string | 예 | 아니오 | 품절 평가 시작일(포함) | YYYY-MM-DD, 서울 | 분석 실행 | 2026-09-01 | 기간 확인 후 재전달 |
| stockout_period_end | string | 예 | 아니오 | 품절 평가 종료일(포함) | 시작일 이상 | 분석 실행 | 2026-11-30 | 기간 확인 후 재전달 |
| had_stockout | boolean | 예 | 예 | 기간 중 품절 | true/false/null | 평가 기간 품절 기록 | false | null은 담당자 검토, 누락은 계약 오류 |
| supplier_id | integer | 예 | 예 | 선택 거래처 | DB ID | 공급 정보 | 8 | 검토 |
| lead_days | number | 예 | 예 | 납기 | 일≥0 | 공급 정보 | 2 | 검토 |
| available | number | 예 | 예 | 판매 가능 | 개≥0 | 재고 | 20 | 검토 |
| incoming | number | 예 | 예 | 기간 내 확정 잔량 | 개≥0 | 발주 | 6 | 검토 |
| minimum | integer | 예 | 예 | 최소 주문 | 개≥0 | 정책·공급 정보 | 12 | 검토 |
| multiple | integer | 예 | 예 | 묶음 | 개>0 | Mock 정책 | 6 | 검토 |
| unit_cost | number | 예 | 예 | 매입가 | 원/개 | 공급 정보 | 950 | 검토 |
| sale_price | number | 예 | 예 | 판매가 | 원/개 | 상품 | 1500 | 검토 |

**CONFIRMED · 조회 전 확인.** 지정 DB에서 회사·POS가 한 조합으로 확인된 경우에만 조회한다. 초안 생성 경계에서도 같은 DB·회사인지 대조한다. 매핑 오류는 DC-08에 기록하고 전체 실행을 중단한다.

**판매 대조 방법.** 서울 영업일 기준으로 완료 판매와 반품을 각각 상품·월별로 합산해 원본과 맞춘다. 순판매만 같아 판매 누락과 반품 누락이 서로 상쇄된 경우는 통과시키지 않는다. 원본의 관찰 기간과 수집 범위까지 확인해야 무거래일을 0으로 인정한다. sales_reconciled는 제안한 내부 전달 필드다.

VERIFIED GET /erpilot/live-inventory는 한 객체 {asOf, months, salesSource, products, sales}를 반환한다. 실제 sales[].id는 POS 행 정수, Mock에서는 문자열이며 productId가 CVS 코드다. MVP는 평가 기간과 시험 상품별 품절 증빙을 입력받는다. 실점포 자료가 없으면 null을 전달한다. 실제 원장 선택은 후속 연동 시 결정한다. 승인 토큰은 AI 입력에서 제외한다.

정상·예외 전달 예시는 7절 DC-01 참조.

### DC-02 · 분석 및 추천 · v0.4

FR-03·04·06·09 / WF-02. B → C·D. 계산 종료 후 상품 단건. 기준은 DC-01과 저장한 계산 결과다.

| 필드명 | 타입 | 필수 여부 | Nullable | 의미 | 단위·허용값 | 데이터 출처 | 예시 | 누락·오류 시 처리 |
|---|---|---|---|---|---|---|---|---|
| batch_id | string | 예 | 아니오 | 실행 | ID | DC-01 | B1 | 중단 |
| product_id | string | 예 | 아니오 | 상품 | 코드 | DC-01 | CVS-001 | 중단 |
| status | string | 예 | 아니오 | 상품 판정 | RECOMMENDED/NO_ORDER_REQUIRED/REVIEW_REQUIRED | 계산 | RECOMMENDED | 보류 |
| daily_demand | number | 예 | 예 | 예상 일평균 | 개/일 | 계산 | 13.4032 | 미계산 null |
| change_pct | number | 예 | 예 | 전월 대비 | % | 계산 | 55 | 기준 0은 검토 |
| quantity | integer | 예 | 예 | 최종 추천 | 개≥0 | 계산 | 30 | 검토 시 null |
| cost | number | 예 | 예 | 추천 매입액 | 원 | 계산 | 28500 | 검토 시 null |
| reason | string | 예 | 예 | 검토 이유 | 8절 코드 | 계산 | null | 검토면 필수 |

CONFIRMED 직전 월·전전 월의 달력 일수로 나눈 순판매에 70:30을 적용한다. 변화율 ≥+30% 또는 ≤−30%이면 이상 징후. 목표 = ceil(일평균×(납기+점검 1일+안전재고 1일)). 목표에서 판매 가능·기간 내 확정 입고를 빼고 양수이면 최소량 적용 후 묶음 올림. 관찰 이력 30일 미만, 두 월의 대조 결과가 false·null, 유효 공급 조건이 0행·복수 행, 발주 단위 미확인, 품절 이력이 true 또는 null이거나 납기가 누락되면 검토한다. VERIFIED 계산기의 SUFFICIENT_STOCK은 내부 NO_ORDER_REQUIRED에 대응한다. P1 유행 보정은 FR-10의 별도 후보로, 출처·발표일·기본/보정 수량 확장 규격은 미결정이다.

정상·예외 전달 예시는 7절 DC-02 참조.

### DC-03 · 규정 검색 · v0.4

FR-05·06 / WF-05 색인, WF-02·04·06 검색. C의 pgvector 검색기 → Policy/Verifier. 질문 한 건당 검색 결과 한 배열. 원문은 운영 매뉴얼이다.

| 필드명 | 타입 | 필수 여부 | Nullable | 의미 | 단위·허용값 | 데이터 출처 | 예시 | 누락·오류 시 처리 |
|---|---|---|---|---|---|---|---|---|
| query_id | string | 예 | 아니오 | 검색 식별자 | ID | 검색기 | Q1 | 재요청 |
| hits | array | 예 | 아니오 | 검색된 근거 | 0개 이상 | pgvector | 7절 | 누락은 오류 |
| hits[].document | string | 예 | 아니오 | 문서명 | 원문 이름 | 메타데이터 | 입고 지침 | 근거 제외 |
| hits[].clause | string | 예 | 아니오 | 조항 | 원문 위치 | 매뉴얼 | 2조 | 근거 제외 |
| hits[].version | string | 예 | 아니오 | 규정 판본 | 원문 버전 | 매뉴얼 | demo | 근거 제외 |
| hits[].text | string | 예 | 아니오 | 인용 구절 | 원문 | 검색 결과 | 누적 입고량을 확인한다. | 근거 제외 |

빈 결과는 근거 부족으로 이관한다. 저장소 조회 자체가 실패하면 DC-08 RAG_READ_FAILED를 전달한다. CONFIRMED pgvector 사용. UNDECIDED 임베딩·차원·거리·Top-K·최소 관련도. 예시 조항은 모의 문구다.

정상·예외 전달 예시는 7절 DC-03 참조.

### DC-04 · 분석·검증 결과 · v0.4

FR-05·06·09 / WF-02·04·06. C → D. 상품 추천 한 건의 분석·규정 검증 후 전달. 수치는 DC-02를 키로 재결합한다.

| 필드명 | 타입 | 필수 여부 | Nullable | 의미 | 단위·허용값 | 데이터 출처 | 예시 | 누락·오류 시 처리 |
|---|---|---|---|---|---|---|---|---|
| batch_id | string | 예 | 아니오 | 실행 | ID | DC-02 | B1 | 차단 |
| product_id | string | 예 | 아니오 | 상품 | 코드 | DC-02 | CVS-001 | 차단 |
| verdict | string | 예 | 아니오 | 검증 판정 | PASS/REVIEW_REQUIRED | Verifier | PASS | 이관 |
| summary | string | 예 | 아니오 | 근거·조치 설명 | 텍스트 | 분석·규정 에이전트 | 판매가 증가했다. | 이관 |
| evidence | array[string] | 예 | 아니오 | 검증된 문서·버전·조항 참조 | 원문 참조 | DC-03 | 7절 | 규정 안내에 근거 없으면 이관 |
| retry_count | integer | 예 | 아니오 | 재검증 횟수 | 0/1 | Verifier | 0 | 중단 |

수치 설명은 DC-02와 대조하고 인용은 해당 검색의 DC-03 결과와 대조한다. 잘못된 결과는 최대 한 번 재분석·재검증한다. 운영 문의는 상품 없는 경우 query_id를 상관키로 쓰는 별도 변형 제안이며 세부 구조는 미정이다.

정상·예외 전달 예시는 7절 DC-04 참조.

### DC-05 · 승인 요청·결과 · v0.4

FR-07 / WF-03. D의 Form → 인증된 승인 처리기 → D. 요청은 한 배치·한 버전, items는 일괄 검토 목록. 기준은 approval_requests와 최신 Odoo 조회다.

| 필드명 | 타입 | 필수 여부 | Nullable | 의미 | 단위·허용값 | 데이터 출처 | 예시 | 누락·오류 시 처리 |
|---|---|---|---|---|---|---|---|---|
| approval_request_id | string | 예 | 아니오 | 승인 시도 | ID | D | A2 | 거절 |
| batch_id | string | 예 | 아니오 | 추천 실행 | ID | D | B1 | 거절 |
| revision | integer | 예 | 아니오 | 내역 버전 | ≥1 | D | 2 | 오래된 버전 거절 |
| issued_at | string | 요청 | 아니오 | 서버 발급 시각 | ISO 시각 | 승인 서버 | 7절 | 차단 |
| expires_at | string | 요청 | 아니오 | 만료 시각 | ISO 시각 | 서버 | 7절 | 차단 |
| items | array | 요청 | 아니오 | 승인 대상 | 1개 이상 | 검토 목록 | 7절 | 차단 |
| items[].product_id | string | 요청 | 아니오 | 상품 | 코드 | DC-02 | CVS-001 | 거절 |
| items[].quantity | integer | 요청 | 아니오 | 수정 후 수량 | 개 | 담당자 | 24 | 정책 재검증 |
| items[].cost | number | 요청 | 아니오 | 수정 후 금액 | 원 | 서버 재계산 | 22800 | 불일치 재승인 |
| decision | string | 요청 | 아니오 | 의사 표시 | APPROVE/REJECT | Form | APPROVE | 차단 |
| status | string | 결과 | 아니오 | 승인 상태 | APPROVED/REJECTED/EXPIRED | 서버 | EXPIRED | 쓰기 차단 |
| error_code | string | 결과 | 예 | 결과 사유 | 8절 코드 | 서버 | APPROVAL_EXPIRED | 성공이면 null |

단일 점포의 지정 승인자만 Form 조회와 제출을 허용한다. 서버가 확인한 로그인 주체를 지정 계정과 대조한다. 링크 소지나 Form에 적은 이름으로 권한을 부여하지 않는다. 승인·거절 시 서버가 approval_requests에 approval_request_id, batch_id, revision, approver_id(문자열), decided_at(시간대 포함 서버 시각)을 함께 기록한다. approver_id와 decided_at은 서버 기록용 필드이며 Form에서 받지 않는다. 미인증·권한 불일치 시 승인 상태를 바꾸지 않고 DC-08에 AUTH_FAILED를 남긴다. 수정은 최신 단가·마진·재고·최소량·묶음을 다시 검증하고 최종 내역에 재승인한다. 서버는 expires_at = issued_at + 30분으로 저장한다. Form 제출 시 서버 시각이 expires_at 이상이면 EXPIRED로 처리한다. 중복 사용은 새 쓰기를 만들지 않는다. 현재 수동 코드 노드는 인증된 Form이 아니다.

정상·예외 전달 예시는 7절 DC-05 참조.

### DC-06 · 발주 초안 생성 요청·결과 · v0.4

FR-07 / WF-03. D → A(Odoo) → D. CONFIRMED 신규 쓰기 전 DC-01의 지정 DB·회사와 현재 대상이 일치해야 한다. 불일치하면 전체 실행을 중단한다. Data Table은 승인·실행 이력을 기록하고 Odoo가 중복 생성을 막는다. 서버가 승인된 목록의 버전과 공급업체에서 같은 쓰기 키를 재현한다. 동일 키의 처리를 Odoo에서 직렬화한 뒤 한 트랜잭션 안에서 기존 초안을 조회하고, 있으면 해당 ID를 반환한다. 없으면 신규 생성 조건을 확인한다. 업체별 신규 초안을 쓰기 직전 DC-05 서버 기록의 동일한 expires_at을 다시 검사한다. 만료된 요청으로 남은 업체의 초안을 생성하지 않는다. 이미 생성한 업체의 주문 번호는 보존한다. 아래는 목표 어댑터의 한 업체 단위 계약이다. Odoo 주문과 purchase_execution이 결과의 기준이다.

| 필드명 | 타입 | 필수 여부 | Nullable | 의미 | 단위·허용값 | 데이터 출처 | 예시 | 누락·오류 시 처리 |
|---|---|---|---|---|---|---|---|---|
| batch_id | string | 요청 | 아니오 | 실행 | ID | DC-05 | B1 | 차단 |
| approval_request_id | string | 요청 | 아니오 | 유효 승인 | ID | DC-05 | A2 | 차단 |
| revision | integer | 요청 | 아니오 | 승인 버전 | ≥1 | DC-05 | 2 | 차단 |
| supplier_id | integer | 요청 | 아니오 | 거래처 | DB ID | DC-01 | 8 | 차단 |
| items | array | 요청 | 아니오 | 업체 상품 | 1개 이상 | 승인 결과 | 7절 | 차단 |
| items[].product_id | string | 요청 | 아니오 | 상품 | 코드 | 승인 결과 | CVS-001 | 차단 |
| items[].quantity | integer | 요청 | 아니오 | 승인 수량 | 개>0 | DC-05 | 24 | 차단 |
| idempotency_key | string | 예 | 아니오 | 논리적 쓰기 | 불변 키 | D | B1/A2/2/8 | 중단 |
| order_id | integer | 결과 | 예 | ERP 초안 ID | DB ID | Odoo | 701 | 불명확하면 조회 |
| status | string | 결과 | 아니오 | 실행 결과 | COMPLETED/WRITE_UNCERTAIN/FAILED | D | WRITE_UNCERTAIN | 검토 |

VERIFIED POST /erpilot/approved-draft의 실제 요청은 decision=APPROVE, approvalToken(보안 채널), quantity 정수. 응답은 신규 {order,id,state}, 재호출 {order,id,reused:true}. 코드가 최신 수량과 비교하므로 위 수정 수량은 현재 API에 직접 보낼 수 없다. 호출 후 응답 유실은 무조건 재전송하지 않고 업체별 기존 초안을 조회한다.

정상·예외 전달 예시는 7절 DC-06 참조.

### DC-07 · 판매·입고 이벤트 · v0.4

FR-01·02·08 / WF-01·04. A의 Mock 또는 Odoo → D. 한 사건에 한 ID. 판매는 5분/수동, 입고는 검수 등록 시. Odoo 판매·입고 원장이 기준이다.

| 필드명 | 타입 | 필수 여부 | Nullable | 의미 | 단위·허용값 | 데이터 출처 | 예시 | 누락·오류 시 처리 |
|---|---|---|---|---|---|---|---|---|
| event_id | string | 예 | 아니오 | 사건 ID | 재전송 시 동일 | 생산자 | E1 | 보류 |
| kind | string | 예 | 아니오 | 행위 | SALE/RECEIPT | 생산자 | RECEIPT | 거절 |
| product_id | string | 예 | 아니오 | 상품 | 코드 | Odoo | CVS-001 | 검토 |
| occurred_at | string | 예 | 아니오 | 발생 시각 | ISO 시각 | 원천 | 7절 | 보류 |
| quantity | integer | 판매 | 아니오 | 구매 시도 수량 | 개>0 | Mock | 2 | 거절 |
| purchase_order | string | 입고 | 아니오 | 발주번호 | 문자열 | 원장 | P00014 | 조회 중단 |
| ordered_qty | number | 입고 | 아니오 | 주문 수량 | 개≥0 | 원장 | 24 | 중단 |
| received_qty | number | 입고 | 아니오 | 누적 검수량 | 개≥0 | 입고 원장 | 18 | 중단 |
| unit_cost | number | 입고 | 아니오 | 매입 단가 | 원/개≥0 | 발주 | 950 | 중단 |

모의 P00014 부족 6개 × 950원 = 5,700원. 입고 누적량을 이벤트별로 더하지 않는다. VERIFIED 기존 POST /webhook/purchase-order-demo는 purchaseOrder,supplier,product,currency(문자열), orderedQty,receivedQty,unitPrice(0 이상 유한 수)를 받는다. 차이 계산만 수행하며 event_id가 없다. 프로덕션 수신·중복 처리와 원장 재조회는 제안 경로다. 판매 시 판매 가능량을 초과한 수요는 미판매로 기록한다.

정상·예외 전달 예시는 7절 DC-07 참조.

### DC-08 · 공통 오류·실행 기록 · v0.4

FR-01~09 / WF-01~07. 각 처리기 → D의 Data Table 기록기. 단계별 시도 한 건, 성공도 동일 구조로 남긴다.

| 필드명 | 타입 | 필수 여부 | Nullable | 의미 | 단위·허용값 | 데이터 출처 | 예시 | 누락·오류 시 처리 |
|---|---|---|---|---|---|---|---|---|
| run_id | string | 예 | 아니오 | 실행 상관키 | ID | n8n | run-1 | 수신 경계에서 생성 |
| stage | string | 예 | 아니오 | 발생 단계 | WF-01~07 | n8n | WF-02 | 보류 |
| status | string | 예 | 아니오 | 단계 결과 | OK/FAILED/SKIPPED/WRITE_UNCERTAIN/REVIEW_REQUIRED | 실행기 | FAILED | 보류 |
| error_code | string | 예 | 예 | 사유 | 8절 코드 | 실행기 | ODOO_READ_FAILED | 성공은 null |
| attempt | integer | 예 | 아니오 | 최초 포함 시도 | ≥1 | 실행기 | 1 | 보류 |
| batch_id | string | 예 | 예 | 배치 연계 | ID | D | B1 | 배치 없는 실행 null |
| event_id | string | 선택 | 아니오 | 이벤트 연계 | ID | DC-07 | E1 | 이벤트 중복이면 필수 |

Data Table 구성안은 recommendation_batches(배치), recommendation_items(상품 결과), approval_requests(만료·승인 버전), purchase_execution(업체별 쓰기), processed_events(이벤트), execution_logs(실행·오류)다. PROPOSED 로그 저장 시 서버 시각을 부여하고 비밀값·토큰·원문 HTTP 헤더는 제외한다.

정상·예외 전달 예시는 7절 DC-08 참조.

## 6. Odoo 원본 필드 매핑

아래 VERIFIED는 replenishment.py의 read_pos_sales·snapshot·approved_draft가 읽거나 쓰는 필드다. HTTP 응답은 가공값이며 Odoo 모델 필드와 철자가 다르다.

| Odoo 모델·원천 | 원천 필드·조건 | 현재 JSON → 내부 필드 | 해석 |
|---|---|---|---|
| product.product | default_code, id, name | products[].id → product_id, odooProductId → ERP PK | SKU와 DB 정수 키를 분리. 매핑이 유일하지 않으면 검토 |
| pos.config | company_id, name | 점포 선택 → store_id | 회사와 지정 이름으로 단일 레지스터 검색. store_id 자체는 매핑 미확인 |
| pos.order.line | product_id, qty, order_id.date_order, order_id.state, order_id.session_id.config_id | sales[].productId,soldOn,quantity,returns,status → months | paid/done/invoiced만 사용. qty 음수는 반환 수량. 서울 날짜로 집계 |
| product.product | free_qty, lst_price | available → available, salePrice → sale_price | 코드는 음수 free_qty를 0으로 제한함. 조회 실패와 별개 |
| 상품 seller_ids의 공급 행 | partner_id.id, price_discounted, delay, min_qty, uom_id, 통화·회사·유효일 | vendorId,unitCost,leadDays,minimum → supplier_id,unit_cost,lead_days,minimum | 조건에 맞는 공급 행이 정확히 하나여야 함. 최소량은 Mock 최소와 공급 최소 올림 중 큰 값 |
| purchase.order.line | order_id.state=purchase, date_planned, product_qty, qty_received, uom_id | confirmedIncoming → incoming | 현재부터 납기+2일 안의 미입고 잔량, 상품 단위로 환산 |
| ir.config_parameter의 상품 스냅샷 | products[].multiple, minimum | multiple, minimum | 공급 정책 일부가 Mock에 의존. 실제 묶음 마스터 미확인 |
| purchase.order / order_line | partner_id, company_id, origin, product_id, product_qty, price_unit | id → order_id | 새 초안 생성. 동일 출처의 기존 초안은 재사용 |
| 품절 기간·이력 완전성·입고 이벤트 ID | **매핑 미확인** | had_stockout,history_days,event_id | POS 판매 0만으로 품절이나 이력 시작일을 판정할 수 없음 |

## 7. 정상·예외 Mock Payload

모두 오프라인 개발용 JSON이다. DC-01은 한 상품 예시이며 월 3개는 2026년 12월 1일 기준이다. 여러 사례를 담은 배열은 독립 시험 케이스 목록이다. 실패가 DC-08 객체이면 생산자의 정상 출력 대신 오류 기록기로 전달한다.

### DC-01

정상

```json
{
  "product_id": "CVS-001",
  "store_id": "S1",
  "batch_id": "B1",
  "months": [
    {
      "month": "2026-11",
      "net_sales": 450
    },
    {
      "month": "2026-10",
      "net_sales": 300
    },
    {
      "month": "2026-09",
      "net_sales": 300
    }
  ],
  "sales_reconciled": true,
  "history_days": 90,
  "stockout_period_start": "2026-09-01",
  "stockout_period_end": "2026-11-30",
  "had_stockout": false,
  "supplier_id": 8,
  "lead_days": 2,
  "available": 20,
  "incoming": 6,
  "minimum": 12,
  "multiple": 6,
  "unit_cost": 950,
  "sale_price": 1500
}
```

예외

```json
{
  "run_id": "run-1",
  "stage": "WF-02",
  "status": "FAILED",
  "error_code": "INVENTORY_READ_FAILED",
  "attempt": 1,
  "batch_id": "B1"
}
```

### DC-02

정상

```json
{
  "batch_id": "B1",
  "product_id": "CVS-001",
  "status": "RECOMMENDED",
  "daily_demand": 13.403225806451612,
  "change_pct": 55,
  "quantity": 30,
  "cost": 28500,
  "reason": null
}
```

예외

```json
{
  "batch_id": "B1",
  "product_id": "CVS-001",
  "status": "REVIEW_REQUIRED",
  "daily_demand": null,
  "change_pct": null,
  "quantity": null,
  "cost": null,
  "reason": "STOCKOUT_HISTORY"
}
```

### DC-03

정상

```json
{
  "query_id": "Q1",
  "hits": [
    {
      "document": "입고 지침",
      "clause": "2조",
      "version": "demo",
      "text": "누적 입고량을 확인한다."
    }
  ]
}
```

예외

```json
{
  "query_id": "Q1",
  "hits": []
}
```

### DC-04

정상

```json
{
  "batch_id": "B1",
  "product_id": "CVS-001",
  "verdict": "PASS",
  "summary": "지난달 일평균 판매가 증가했다.",
  "evidence": [
    "발주 정책/demo/1조"
  ],
  "retry_count": 0
}
```

예외

```json
{
  "batch_id": "B1",
  "product_id": "CVS-001",
  "verdict": "REVIEW_REQUIRED",
  "summary": "인용 조항을 확인할 수 없어 검토가 필요하다.",
  "evidence": [],
  "retry_count": 1
}
```

### DC-05

정상

```json
{
  "approval_request_id": "A2",
  "batch_id": "B1",
  "revision": 2,
  "issued_at": "2026-12-01T09:00:00+09:00",
  "expires_at": "2026-12-01T09:30:00+09:00",
  "items": [
    {
      "product_id": "CVS-001",
      "quantity": 24,
      "cost": 22800
    }
  ],
  "decision": "APPROVE"
}
```

예외

```json
{
  "approval_request_id": "A2",
  "batch_id": "B1",
  "revision": 2,
  "status": "EXPIRED",
  "error_code": "APPROVAL_EXPIRED"
}
```

### DC-06

정상

```json
{
  "batch_id": "B1",
  "approval_request_id": "A2",
  "revision": 2,
  "supplier_id": 8,
  "items": [
    {
      "product_id": "CVS-001",
      "quantity": 24
    }
  ],
  "idempotency_key": "B1/A2/2/8"
}
```

예외

```json
{
  "idempotency_key": "B1/A2/2/8",
  "order_id": null,
  "status": "WRITE_UNCERTAIN"
}
```

### DC-07

정상

```json
{
  "event_id": "E1",
  "kind": "RECEIPT",
  "product_id": "CVS-001",
  "occurred_at": "2026-12-01T12:00:00+09:00",
  "purchase_order": "P00014",
  "ordered_qty": 24,
  "received_qty": 18,
  "unit_cost": 950
}
```

예외

```json
{
  "run_id": "run-1",
  "stage": "WF-04",
  "status": "SKIPPED",
  "error_code": "DUPLICATE_EVENT",
  "attempt": 1,
  "batch_id": "B1",
  "event_id": "E1"
}
```

### DC-08

정상

```json
{
  "run_id": "run-1",
  "stage": "WF-02",
  "status": "OK",
  "error_code": null,
  "attempt": 1,
  "batch_id": "B1"
}
```

예외

```json
{
  "run_id": "run-1",
  "stage": "WF-02",
  "status": "FAILED",
  "error_code": "ODOO_READ_FAILED",
  "attempt": 1,
  "batch_id": "B1"
}
```

### 품절 이력 경계 사례

다른 입력은 DC-01 정상 예시와 같다. 아래는 값 하나를 바꿨을 때의 기대 결과다. 사유 코드 이름은 PROPOSED다.

| stockout_period_start | string | 예 | 아니오 | 품절 평가 시작일(포함) | YYYY-MM-DD, 서울 | 분석 실행 | 2026-09-01 | 기간 확인 후 재전달 |
| stockout_period_end | string | 예 | 아니오 | 품절 평가 종료일(포함) | 시작일 이상 | 분석 실행 | 2026-11-30 | 기간 확인 후 재전달 |
| had_stockout | DC-02 상태 | quantity / cost | reason |
|---|---|---|---|
| false (기간 전체를 확인했고 품절 없음) | RECOMMENDED | 30 / 28500 | null |
| true (품절 기록 있음) | REVIEW_REQUIRED | null / null | STOCKOUT_HISTORY |
| null (기록을 확인할 수 없음) | REVIEW_REQUIRED | null / null | STOCKOUT_UNKNOWN |

### 추가 통합 사례

DC-02 순서대로 재고 충분, 급감, 두 달 이력 부족이다. 급증은 위 DC-02 정상 예시(15개/일 대 300÷31개/일, +55%)다. 급감 사례는 두 달 일평균 5·10개, 납기 2일, 가용·입고 예정 0개, 6개 묶음으로 계산했다.

```json
[
  {
    "batch_id": "B1",
    "product_id": "CVS-001",
    "status": "NO_ORDER_REQUIRED",
    "daily_demand": 13.403225806451612,
    "change_pct": 55,
    "quantity": 0,
    "cost": 0,
    "reason": null
  },
  {
    "batch_id": "B1",
    "product_id": "CVS-001",
    "status": "RECOMMENDED",
    "daily_demand": 6.5,
    "change_pct": -50,
    "quantity": 30,
    "cost": 28500,
    "reason": null
  },
  {
    "batch_id": "B1",
    "product_id": "CVS-001",
    "status": "REVIEW_REQUIRED",
    "daily_demand": null,
    "change_pct": null,
    "quantity": null,
    "cost": null,
    "reason": "INSUFFICIENT_HISTORY"
  }
]
```

DC-05 승인 성공과 같은 요청의 중복 수신(새 초안 생성 없음)

```json
[
  {
    "approval_request_id": "A2",
    "batch_id": "B1",
    "revision": 2,
    "status": "APPROVED",
    "error_code": null
  },
  {
    "approval_request_id": "A2",
    "batch_id": "B1",
    "revision": 2,
    "status": "APPROVED",
    "error_code": "DUPLICATE_APPROVAL"
  }
]
```

DC-06 초안 확인, DC-07 판매, DC-08 RAG 조회 장애(서로 다른 경계의 예시)

```json
[
  {
    "idempotency_key": "B1/A2/2/8",
    "order_id": 701,
    "status": "COMPLETED"
  },
  {
    "event_id": "E2",
    "kind": "SALE",
    "product_id": "CVS-001",
    "occurred_at": "2026-12-01T12:05:00+09:00",
    "quantity": 2
  },
  {
    "run_id": "run-2",
    "stage": "WF-06",
    "status": "FAILED",
    "error_code": "RAG_READ_FAILED",
    "attempt": 1,
    "batch_id": null
  }
]
```

## 8. 오류 및 상태 관리

아래 영문 사유 코드는 **PROPOSED**다. FRD §8.2의 배치 상태와 상품 판정, DC-08의 실행 상태는 별도 필드다. 정상 배치는 RECEIVED → ANALYZING → WAITING_APPROVAL → APPROVED → CREATING_DRAFT → COMPLETED. 모든 업체의 초안 ID 확인 전에는 배치를 완료하지 않는다.

| 사유 코드 | 전달값·상태 | 후속 처리 |
|---|---|---|
| INSUFFICIENT_HISTORY / STOCKOUT_HISTORY / STOCKOUT_UNKNOWN / MISSING_LEAD | DC-02 REVIEW_REQUIRED, quantity·cost=null | 담당자가 이력·품절·납기 확인 |
| ZERO_BASE | DC-02 REVIEW_REQUIRED, change_pct=null | 0으로 나누지 않고 검토 |
| INVENTORY_READ_FAILED / ODOO_READ_FAILED | DC-08 FAILED. 정상 재고·판매 응답 없음 | 조회 제한·일시 장애는 간격을 늘려 최대 2회 재시도 |
| STORE_MAPPING_INVALID | DC-08 FAILED | POS 0개·복수 또는 대상 DB·회사 불일치. 전체 실행 중단 |
| SALES_UNRECONCILED / SUPPLY_TERMS_INVALID | DC-02 REVIEW_REQUIRED, quantity·cost=null | 판매·반품 대조 실패 또는 공급 조건·묶음 불명확. 해당 상품만 승인 목록에서 제외 |
| AUTH_FAILED | DC-08 FAILED | 재시도 없이 중단·관리자 통지 |
| RAG_NO_HITS / RAG_READ_FAILED | DC-03 hits=[] / DC-08 FAILED | 전자는 정상 검색 후 근거 없음, 후자는 조회 장애. 모두 규정 판단 유보 |
| AI_VERIFY_FAILED | DC-04 REVIEW_REQUIRED | 한 번 재분석·재검증 후 담당자 이관 |
| APPROVAL_EXPIRED / DUPLICATE_APPROVAL | DC-05 EXPIRED / 기존 승인 결과와 중복 사유 | 만료 시 새 요청, 중복 시 추가 쓰기 차단 |
| DUPLICATE_EVENT | DC-08 SKIPPED, event_id 유지 | 판매·입고 모두 이미 완료된 이벤트면 재반영 금지. 처리 중·결과 불명은 기존 결과 확인 |
| WRITE_UNCERTAIN | DC-06 WRITE_UNCERTAIN, order_id=null | 기존 초안 조회·담당자 확인, 무조건 재생성 금지 |
| DISCORD_SEND_FAILED | DC-08 FAILED | 알림만 최대 2회 재시도. 배치·ERP 쓰기 반복 금지 |

## 9. 남은 미결정 사항과 추천안

아래 추천은 **PROPOSED**다. P01·P02·P03의 정책은 1절 ⑦~⑨에서 확정했다. 데모 DB·회사·POS 실값 확인과 원본 대조는 구현·검증 작업으로 남는다.

| 순서 / 항목 | 3~4일 일정의 추천안 | 근거와 이유 | 결정 후 확인할 것 |
|---|---|---|---|
| 1 · P05 판매·입고 이벤트 경합 | MVP는 이벤트 쓰기 경로를 하나로 직렬화한다. 이벤트 ID와 처리 결과를 저장하고 응답 유실 시 원장 반영 여부부터 확인한다. | FRD §8.4~5의 Data Table은 구성안이며 원자적 선점이 확인되지 않았다. 같은 이벤트로 재고가 두 번 바뀌는 위험이 가장 크다. 업체별 발주 초안의 중복 방지는 기존 결정대로 Odoo가 담당한다. | 같은 이벤트 동시 전달, ERP 반영 직후 기록 실패를 각각 재현해 재반영이 없는지 확인 |
| 2 · P08 입고 이벤트 수신 | 첫날 실제 이벤트 전달 가능 여부를 확인한다. 연결이 어려우면 확정된 시험 발주에 수동 이벤트를 보내고 Odoo 누적 입고량을 조회하는 경로까지 시연한다. | 기존 데모 웹훅은 입력값 차이만 계산한다. 수신 경로와 원장 조회를 나누면 실제 연동 범위를 분명하게 보여줄 수 있다. | 부분 입고 두 번 후 누적량을 대조. 자동 수신 여부를 시연 기록에 표시 |
| 3 · P04 변화율 판정 위치 | Code Node에서 원래 수치로 판정하고 표시할 때만 반올림한다. | FRD §5.2에서 ±30% 경계와 기준 판매량 0의 검토 처리는 이미 확정했다. 기존 계산기 반환값에는 변화율이 없어 산출·전달 위치만 정하면 된다. | +30%, −30%, 기준 0과 경계 바로 안쪽 값을 확인 |
| 4 · P10 예약 실행·일일 보고 | 매일 09시 추천 배치 하나를 실행하고, 추천 0건에도 완료 보고를 보낸다. 조회 실패는 오류 알림으로 보낸다. | 현재 추천 JSON은 수동 실행이며 Discord 요약은 추천 목록이 비면 생략된다. 점주가 발주 불필요와 실행 실패를 구별할 수 있다. | 정상 추천·0건·조회 실패가 각각 다른 결과로 보이는지 확인 |
| 5 · P09 RAG 검색 기준 | FRD §6.3 후보 설정 하나로 시작해 발주·승인·부분 입고 질문과 근거 없는 질문을 시험한다. 조항을 찾고 인용할 수 있는지 본 뒤 검색 개수·관련도 기준을 정한다. | pgvector 사용은 확정됐지만 운영 규정에 맞는 검색 품질 실측은 없다. 짧은 일정에는 대표 질문에서 오안내를 거르는 편이 우선이다. | 정확한 문서·조항 반환, 근거 부족 시 담당자 이관 |
| 6 · 운영 문의 식별자 / 통화 | 상품 없는 문의는 query_id로 검색·답변을 연결하고, 데모 보고의 금액 합계는 KRW 한 통화로 제한하는 안을 권한다. | DC-04는 상품 단위지만 규정 질문에는 상품이 없을 수 있다. DC-01 데모 비용은 원화이고 환율 정책은 없다. | 상품 없는 문의 추적, 혼합 통화 합산 방지 |
| 후속 · P11 유행 보정 | P0 완료 후 출처 한 곳과 유효 기간·보정 상한을 정해 기본 추천과 비교한다. | FR-10은 P1이며 당시 이용 가능했던 자료와 비교 기준이 필요하다. | 기본·보정 수량 재현, 자료 누락 시 기본 추천 |
| 후속 · 실점포 품절 원장 | 실제 연동 착수 시 제공처와 상품·기간 필드 매핑을 결정한다. | ⑥의 MVP는 시험 데이터와 세 상태 판정까지다. 자료가 없으면 null로 처리할 수 있다. | 원장의 기간 범위와 누락 여부 확인 |

다점포 권한 관리와 승인자 관리 화면은 후속 범위다.
### 확정 정책을 적용하기 위한 구현 과제

- **만료** — 현재 Odoo 토큰은 2시간이며 만료 비교는 초과(>)다. Form과 Odoo가 같은 서버 만료 시각을 사용하고 정각부터 신규 쓰기를 막도록 연결해야 한다.
- **승인** — 현재 API는 계산 수량과 같은 단일 상품만 받는다. 수정된 최종 목록을 승인 버전에 연결하고, 업체별 생성·조회·부분 성공 복구를 구현해야 한다.
- **품절** — 계산기는 Mock 품절을 경고로 표시하고 실제 POS 응답에는 품절 이력이 없다. 시험 데이터에서 세 값을 전달하고 계산 전에 검토 분기를 적용해야 한다.

## 10. 문서 정합성 검수 결과

- 계약 8개에서 각 생산자·소비자, 성공·오류 전달 경로와 단위를 대조했다. DC-05의 24개 수정안은 6개 묶음과 최소 12개를 충족하고 950원 × 24 = 22,800원이다. 현 API가 수용하는 예시는 아니다.
- DC-01 예시에서 예상 일판매량 약 13.4032, 목표 54개, 기본 필요량 28개, 최종 30개·28,500원이다. 입고 예시는 24−18=6개이며 테스트 입력으로만 쓴다.
- JSON은 예시 객체를 직렬화해 작성하고 구문을 확인했다. 실환경 메시지 호환·인증·동시성·워크플로 실행은 미검증이다. 모의 객체로 계약 간 전달을 확인하고, 인증·동시 요청·응답 유실은 구현 후 실제 경로에서 검증한다.
- 계약 표에서 ‘예’는 모든 정상 메시지에서 필수, ‘요청/결과/판매/입고’는 해당 메시지 유형에서 필수다. 예외의 DC-08 메시지는 DC-08 표를 따른다.

## 11. 변경 관리 규칙

PROPOSED. 9절의 남은 항목은 PM과 해당 생산자·소비자가 결정한 뒤 필드 표, 원본 매핑, Mock, 오류 처리 예시를 함께 갱신한다. 필수 필드 추가·삭제, 타입·단위·상태 의미 변경은 호환성에 영향을 주므로 양측 적용 시점을 합의한다. 1절의 PM 결정은 확정 기준으로 사용한다. 나머지 제안 필드와 구현 방식은 개발팀 검토 대상이다.
