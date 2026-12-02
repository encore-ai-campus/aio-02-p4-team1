# 편AI점 데이터 계약서 v0.6

> 버전 안내 · 이 문서의 A~D 표기와 Form은 v0.6 작성 당시의 담당 구분과 입력 방식이다. 현재 담당 범위는 [FRD 11.3절](FRD.md#113-역할-분담안)을 따른다. DC-05 승인 입력은 Discord 버튼·수량 입력창, DC-09 문의 입력은 Discord 봇을 거쳐 n8n Webhook으로 전달한다. 승인자 인증·만료·중복 검사 기준은 계속 적용한다.

**PM 결정 반영본 · 기술 명세 검토용** · 2026-12-01 · 기준 소스 3e78c7d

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

### v0.5 PM 확정 정책 · CONFIRMED

| ID | 승인된 업무 규칙 |
|---|---|
| PM-01 | 수정 수량은 0 이상의 정수. 0은 묶음·최소량 검사에서 제외하고 제외 목록에 기록한다. 모두 0이면 ERP 쓰기 없음. |
| PM-02 | 기존 미확정 초안이 있으면 초안 ID·공급업체·현재 수량·추천 수정 수량을 보여준다. 확정 입고에 포함하지 않는다. 신규 중복 생성, 임의 수정·삭제 금지. 승인 뒤 실제 수정은 PM-12에 따른다. |
| PM-03 | 업체별 성공 주문을 재승인 이후에도 보존한다. 확인된 실패 업체만 새 승인에 포함하고 불명확한 쓰기는 원장을 먼저 조회한다. |
| PM-04 | 품절 판정 기간은 직전 두 완료 달력 월이다. 최근 세 완료 월의 판매 조회와 구분한다. 품절 true·미확인 null은 검토하고, 판매 0으로 품절을 추정하지 않는다. |
| PM-05 | 반올림 전 변화율 ≥+30% 또는 ≤−30%는 이상징후다. AI가 변화와 대응을 설명하고 계산은 계속한다. 기준 0·필수 자료 부족은 검토한다. |
| PM-06 | 추천보다 많은 수량도 허용한다. 재고·공급 조건·묶음·최소량·단가를 재검증하고 재고 부담과 비용을 보여준 뒤 승인한다. 수량·예산·마진 상한이나 하한을 추가하지 않는다. |
| PM-07 | 자동 입고 이벤트를 우선 확인하고 수동 전달을 허용한다. 어느 경로든 실제 발주량·누적 입고는 Odoo에서 읽고 이벤트 중복을 차단한다. |
| PM-08 | 추천 0건도 Discord 보고. 정상 발주 불필요, 전부 검토, 일부 조회 실패, 전체 조회 실패를 구분하고 검토 사유를 포함한다. |
| PM-09 | 업무 금액은 KRW만 사용한다. 원천 통화가 다르거나 불명확하면 검토하고 환산·합산하지 않는다. 소수 원화 단가는 PM-15에 따른다. |
| PM-10 | 수동·5분 자동 판매 요청을 같은 쓰기 경로에서 직렬 처리한다. event_id 재수신 시 이전 결과를 조회한다. 반영 여부가 불명확하면 Odoo 판매 원장 확인 전 재쓰기를 보류한다. |
| PM-11 | 요청 수량과 판매 가능량 중 작은 값만 판매한다. 부족분은 미충족 수요로 기록한다. 가용 0이면 판매 행을 만들지 않는다. 수요 예측에는 실제 순판매만 집계한다. |

### v0.6 PM 확정 정책 · CONFIRMED

| ID | 업무 규칙 | 확인할 결과 |
|---|---|---|
| PM-12 (U1) | 기존 초안 수정안을 승인하면 편AI점에 ‘수정안 승인·Odoo 반영 대기’로 기록한다. 점주가 Odoo에서 직접 수정한다. 동일 상품의 신규 생성은 차단한다. | 화면에 발주번호·업체·상품·현재량·목표량을 표시한다. 승인만으로 ERP 반영 완료를 기록하지 않는다. |
| PM-13 (U2) | 같은 점포·업체·상품·발주 단위의 단일 초안 행에는 수정 후 남길 최종 수량을 제안한다. 차이 = 목표량 − 현재량이다. | 기존 12개, 목표 30개면 ‘12 → 30 (+18)’이다. 추천에서 0개로 제외해도 기존 12개는 남으므로 별도 확인을 표시한다. |
| PM-14 (U3) | 같은 상품의 미확정 초안이 여러 건이면 모든 후보의 발주번호·업체·현재량과 전체 미확정 수량을 표시한다. 점주가 Odoo에서 조정할 행을 선택한다. | 같은 단위의 12개 두 건이면 ‘합계 24 / 목표 30 / 차이 +6’이다. 자동 선택·병합·배분·신규 생성 없이 담당자 검토로 넘긴다. |
| PM-15 (U4) | 데모에는 정수 원화 단가를 사용한다. 원천 KRW 단가에 소수 부분이 있으면 원천값을 보존하고 해당 상품을 자동 승인에서 제외한다. | 950원 × 24 = 22,800원은 승인 가능하다. 950.5원은 반올림해 실행하지 않는다. 소수 단가 지원은 화면·Odoo 계산 대조 이후의 후속 범위다. |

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

Docker CLI를 현재 작업 환경에서 찾지 못했다. 실행 중인 Odoo 버전, 설치 모듈 목록, 필드 메타데이터, 실제 레코드와 n8n 배포 상태는 확인되지 않았다. 아래 매핑은 소스에서 참조한 이름으로 한정한다.

## 3. 전체 데이터 전달 구조

A → **DC-01** → B → **DC-02** → C. C는 **DC-03**에서 규정 조항을 받아 **DC-04**로 검증 결과를 D에게 넘긴다. D는 DC-02의 수량과 DC-04의 설명을 묶어 Discord로 알리고 n8n Form으로 **DC-05**를 받는다. 승인된 최신 내역만 **DC-06**으로 A의 초안 생성 API에 전달한다. 판매·입고는 별도 **DC-07**, 모든 단계의 실패·처리 기록은 **DC-08**을 사용한다.

**CONFIRMED 운영 조건.** 단일 점포 30종, 최근 3개월 판매 이력, POS 우선. 판매 생성은 5분 주기와 수동, 발주 점검은 한국시간 매일 09시. 입고 점검은 검수 등록 이벤트에서 시작한다. 승인 후에는 초안까지만 생성한다. 실제 확정 발주·검수는 별도 절차다.

## 4. 공통 데이터 규칙

- **PROPOSED** 내부 필드는 snake_case다. 기존 HTTP JSON은 현재 철자를 유지하고 경계에서 변환한다. 표는 점으로 중첩 필드, []로 배열 원소를 나타낸다. n8n 단건은 `[{json: 객체}]`, N개 상품은 N개 item이다. 배치 승인·검색 결과는 한 item의 배열 필드로 전달한다.
- 날짜는 YYYY-MM-DD, 월은 YYYY-MM, 영업일 경계는 Asia/Seoul. 시각은 시간대가 포함된 ISO 8601 문자열. 수량은 개, 발주 수량과 묶음은 정수, 원천 재고·환산 수량과 일평균은 유한 실수 허용. 예시 금액은 KRW, 비율은 백분율(30 = 30%). 업무 금액은 KRW만 허용한다(PM-09).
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
| idempotency_key | string, 쓰기 호출자 | 점포·원 배치·공급업체의 논리적 생성 건에 고정. 승인 ID·revision이 바뀌어도 재사용 |

이름만으로 중복 방지가 보장되지는 않는다. Odoo 기존 경로는 회사·상품 잠금과 기존 주문 조회를 사용한다. Data Table에 대한 원자적 선점·고유 제약은 미검증이다. 동시성 시험 전 자동 쓰기 활성화 조건은 FRD §8.5를 따른다.

**PROPOSED 버전과 조인.** 메시지 스키마 버전은 n8n 경로 설정에 0.6으로 고정하고 각 상품 행에는 반복하지 않는다. D가 추천 시점에 불변 snapshot_id를 발급한다. B는 (batch_id, product_id, snapshot_id)로 계산하고 C·D가 같은 키의 행만 결합한다. 수정·재승인은 같은 원 배치 안에서 revision을 올리며 당시 조회값을 보존한다. 최신 ERP 재검증으로 승인 내역이 바뀌면 새 버전에서 다시 확인한다. Odoo 쓰기 결과는 원 배치와 업체 키로 추적한다.

## 5. 계약별 입력·출력과 통합 Mock

아래 JSON은 같은 시연 건의 **전체 메시지 예시**다. 포맷·필드명·새 상태명은 PROPOSED, PM 정책은 CONFIRMED다. 같은 식별자를 다음 단계로 넘긴다. 날짜는 서울 기준, 수량은 개, 단가는 원/개, 금액은 원, 마진율·변화율은 %다. nullable 필드에서만 null을 쓴다. 실패한 전체 조회는 상품 메시지 대신 DC-08을 보낸다. 각 계약의 예외는 7절에 있다.

### DC-01 · ERP 조회 (A → B, WF-02 / FR-01)

한 배치에서 상품당 한 행이다. 기존 months의 세 달과 별도로 stockout_period_start/end를 한 번만 정의한다. 상품명은 product.product.name, 공급업체 ID는 seller.partner_id.id다. 공급업체명·원천 통화 코드, 건별 입고, 기존 초안은 **추가 조회/투영 필요**다. Odoo는 date_planned 및 주문량−누적입고를 상품 단위로 환산해 합계만 반환하고 있다. A는 확정 건별 도착 시각·잔량을 전달한다. incoming은 계산 기간 내 해당 잔량의 합이다. 빈 open_drafts는 조회 성공 후 0건, 미조회는 null 및 검토다. 기존 초안은 확정 입고에서 제외한다. 필수 정책·재고·단가 불명은 해당 상품 검토, 점포 매핑 오류는 배치 중단이다.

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
  "stockout_period_start": "2026-10-01",
  "stockout_period_end": "2026-11-30",
  "had_stockout": false,
  "supplier_id": 8,
  "lead_days": 2,
  "available": 20,
  "incoming": 6,
  "minimum": 12,
  "multiple": 6,
  "unit_cost": 950,
  "sale_price": 1500,
  "snapshot_id": "SNP1",
  "product_name": "참치마요 삼각김밥",
  "supplier_name": "한강 신선유통",
  "as_of": "2026-12-01T09:00:00+09:00",
  "sales_period_start": "2026-09-01",
  "sales_period_end": "2026-11-30",
  "currency": "KRW",
  "incoming_lines": [
    {
      "expected_at": "2026-12-01T18:00:00+09:00",
      "remaining_qty": 6
    }
  ],
  "open_drafts": []
}
```
### DC-02 · 수요·추천 (B → C·D, WF-02 / FR-03·04·09)

B는 불변 DC-01과 계산 행을 함께 제공한다. C와 D는 스냅샷 키로 상품명·공급업체·월별 순판매량·재고·확정 입고·묶음·최소량·단가·판매가·통화·기준 시각을 읽는다. 월별 일평균 배열은 직전 두 완료 월의 순서다. DC-01이 없거나 키가 다르면 결합을 중단한다. 날짜별 예상 누적 판매와 그 시점까지의 확정 입고를 비교해 다음 도착 전 품절 위험을 표시한다. 도착일 경계의 시간 환산은 기술 검증 항목이다.

예상 일평균은 지난달 70% + 전전달 30%. 목표 재고는 ceil(일평균 × (납기+2일)). 재고와 기간 내 확정 입고를 차감하고 양수일 때만 최소량 적용 후 묶음 올림. 금액은 추천 수량 × 매입 단가, 단위 마진은 판매가−매입가, 마진율은 단위 마진÷판매가×100(판매가 0이면 null). 이상징후 배열과 보류 사유 reason은 독립이다. 최근 30일 관찰·두 달 판매/반품 대조·품절·공급 조건·KRW 통화와 정수 원화 단가 검사를 통과해야 한다. 검토 시 수량·금액은 null이다.

```json
{
  "batch_id": "B1",
  "product_id": "CVS-001",
  "snapshot_id": "SNP1",
  "status": "RECOMMENDED",
  "monthly_daily": [
    15,
    9.67741935483871
  ],
  "daily_demand": 13.403225806451612,
  "change_pct": 55,
  "target_stock": 54,
  "quantity": 30,
  "cost": 28500,
  "unit_margin": 550,
  "margin_pct": 36.666666666666664,
  "anomalies": [
    "SURGE"
  ],
  "reason": null,
  "pre_arrival_risk": false
}
```
### DC-03 · 규정 검색 (C 검색기 → Policy·Verifier, WF-02·04·05·06 / FR-05)

query_id는 C가 질의마다 생성한다. hits의 식별자·버전·조항·원문은 같은 검색 결과에서 읽는다. hits=[]는 검색 성공·근거 없음, 장애는 DC-08 RAG_READ_FAILED다. 벡터는 색인, 운영 매뉴얼은 원문 기준이다.

```json
{
  "query_id": "Q1",
  "hits": [
    {
      "document_id": "POL",
      "chunk_id": "C1",
      "document": "발주 정책",
      "version": "demo",
      "clause": "1조",
      "text": "상품에 등록된 최소량과 발주 단위를 적용한다."
    }
  ]
}
```
### DC-04 · AI 분석과 검증 (C → D, WF-02·04 / FR-06·09)

PRODUCT는 DC-02 키, RECEIPT는 event_id·purchase_order·order_line_id를 필수로 갖는다. 양쪽 모두 query_id와 실제 인용한 evidence를 전달한다. Verifier는 설명 수치를 계산 결과 또는 입고 결과와 대조하고, 모든 인용을 같은 query_id의 hits에서 문서·버전·청크로 확인한다. 불일치는 한 번 재분석 후 실패 시 이관한다. 운영 문의 응답은 DC-09다.

```json
{
  "batch_id": "B1",
  "product_id": "CVS-001",
  "snapshot_id": "SNP1",
  "kind": "PRODUCT",
  "query_id": "Q1",
  "verdict": "PASS",
  "summary": "일평균 판매량이 55% 증가했다. 6개 묶음으로 30개를 추천한다. 다음 납품 전 판매 추이를 확인한다.",
  "evidence": [
    {
      "document_id": "POL",
      "chunk_id": "C1",
      "version": "demo"
    }
  ],
  "retry_count": 0
}
```
**Discord 전달 예시** (D가 DC-01·02·04를 결합). 알림에는 승인 자격증명을 싣지 않는다.

```json
{
  "batch_id": "B1",
  "product_id": "CVS-001",
  "content": "참치마요 삼각김밥 · 한강 신선유통 · 30개 · 28,500원 · 일평균 판매 +55% · 발주 정책 1조"
}
```
### DC-05 · 승인 (D ↔ 담당자, WF-03 / FR-07)

**A. 서버 → 화면.** 최초에는 추천 30개를 표시한다. 아래는 사용자가 EDIT로 24개를 요청한 후 서버가 최신 원장으로 재검증한 화면이다. 서버가 요청 ID·버전과 30분 만료를 관리한다. 이전 버전 제출은 거절한다.

```json
{
  "batch_id": "B1",
  "approval_request_id": "A2",
  "revision": 2,
  "issued_at": "2026-12-01T09:00:00+09:00",
  "expires_at": "2026-12-01T09:30:00+09:00",
  "items": [
    {
      "product_id": "CVS-001",
      "supplier_id": 8,
      "quantity": 24,
      "unit_cost": 950,
      "cost": 22800,
      "currency": "KRW",
      "recommended_qty": 30,
      "available": 20,
      "minimum": 12,
      "multiple": 6,
      "open_drafts": []
    }
  ],
  "total": 22800,
  "excluded_items": [],
  "previous_successes": [],
  "retry_suppliers": []
}
```
**B. 담당자 → 서버.** 허용하는 입력은 서버가 발급한 요청·버전 참조, EDIT/APPROVE/REJECT, 상품별 희망 수량이다. 서버는 인증된 지정 담당자인지와 목록 소속을 확인한다. 클라이언트의 단가·금액·업체·시각·승인자 필드는 신뢰하지 않는다. APPROVE 제출값이 표시한 버전과 다르면 재계산한 A 화면으로 돌려보낸다. PM-01·06 적용.

```json
{
  "batch_id": "B1",
  "approval_request_id": "A2",
  "revision": 2,
  "decision": "APPROVE",
  "items": [
    {
      "product_id": "CVS-001",
      "quantity": 24
    }
  ]
}
```
**C. 서버 → 실행기.** 서버가 동일 내역을 검증한 시점의 승인 기록을 보존한다. 0개 상품은 excluded_items에 저장하고 실행 items에서 제거한다. 기존 초안이 있으면 조회 결과를 신규 생성 목록에서 뺀다. 단일 후보는 PM-13의 현재량·목표량·차이를 표시한다. 복수 후보는 PM-14의 비교 목록을 제공한다. 단일 수정안 승인 기록에는 대상 주문·행 식별자, 업체·상품, 현재량·목표량, 승인자·승인 시각을 보존하고 Odoo 수동 반영 대기로 표시한다. 기존 초안이 있는 상품을 0개로 제외하면 기존 초안 번호와 잔여 수량을 안내한다. 현행 Form 미구현. 미인증·만료·거절은 DC-06 호출 없음.

```json
{
  "batch_id": "B1",
  "approval_request_id": "A2",
  "revision": 2,
  "status": "APPROVED",
  "approver_id": "demo-manager",
  "decided_at": "2026-12-01T09:05:00+09:00",
  "issued_at": "2026-12-01T09:00:00+09:00",
  "expires_at": "2026-12-01T09:30:00+09:00",
  "items": [
    {
      "product_id": "CVS-001",
      "supplier_id": 8,
      "quantity": 24,
      "unit_cost": 950,
      "cost": 22800,
      "currency": "KRW"
    }
  ],
  "total": 22800,
  "currency": "KRW",
  "excluded_items": [],
  "previous_successes": [],
  "retry_suppliers": [],
  "parent_request_id": null
}
```
### DC-06 · 업체별 초안 (D ↔ A, WF-03 / FR-07)

PROPOSED 서버 전용 요청과 성공 결과. Odoo가 같은 논리 키를 직렬화해 **기존 성공 확인 → 신규 쓰기 직전 만료·최신 승인값 검사 → 초안 생성과 키 기록**을 같은 트랜잭션에서 처리한다. 다른 revision에도 동일한 원 배치·업체 키를 쓴다. 성공 결과를 승인 목록과 상품·수량·단가·금액·통화별로 대조한 후 완료 처리한다. 기존 주문이 불일치하면 새 쓰기를 보류한다. 변경된 단가·수량은 재승인 대상이다. 결과 불명이면 조회부터 한다. 원 장부에 키를 영속화하는 방식은 검증 전이다.


```json
{
  "batch_id": "B1",
  "approval_request_id": "A2",
  "revision": 2,
  "idempotency_key": "S1/B1/8",
  "supplier_id": 8,
  "action": "CREATE_DRAFT",
  "items": [
    {
      "product_id": "CVS-001",
      "supplier_id": 8,
      "quantity": 24,
      "unit_cost": 950,
      "cost": 22800,
      "currency": "KRW"
    }
  ]
}
```

```json
{
  "batch_id": "B1",
  "approval_request_id": "A2",
  "revision": 2,
  "idempotency_key": "S1/B1/8",
  "supplier_id": 8,
  "status": "COMPLETED",
  "order_id": 701,
  "purchase_order": "P00701",
  "items": [
    {
      "product_id": "CVS-001",
      "supplier_id": 8,
      "quantity": 24,
      "unit_cost": 950,
      "cost": 22800,
      "currency": "KRW"
    }
  ]
}
```
VERIFIED 현재 POST /erpilot/approved-draft는 decision=APPROVE, approvalToken, quantity를 받아 최신 기본 추천과 같은 정수만 허용한다. 신규 {order,id,state}, 재사용 {order,id,reused} 응답이다. 서명별 origin과 상품 잠금은 새 승인 ID에 걸친 업체별 중복 방지를 입증하지 않는다. 기존 미확정 초안 제안(PROPOSE_EXISTING_CHANGE)은 승인 시 MANUAL_UPDATE_PENDING(제안 상태명)으로 기록한다. DC-06 신규 생성·수정 API를 호출하지 않는다.

### DC-07 · 판매·입고 (A ↔ D, WF-01·04 / FR-02·08)

판매 요청의 quantity는 고객 요청량이다. 결과 actual_qty=min(요청량,판매 가능량), unmet_qty=요청량−실판매량. soldOn 집계에는 실판매·실반품만 사용한다. 판매 전후 재고는 같은 상품 단위이며 실판매 0이면 sale_id=null이다. 두 요청 방식 모두 같은 event_id 처리 기록을 조회한다.

```json
{
  "kind": "SALE",
  "event_id": "E2",
  "product_id": "CVS-001",
  "quantity": 5,
  "occurred_at": "2026-12-01T12:05:00+09:00"
}
```

```json
{
  "kind": "SALE",
  "event_id": "E2",
  "product_id": "CVS-001",
  "quantity": 5,
  "occurred_at": "2026-12-01T12:05:00+09:00",
  "actual_qty": 3,
  "unmet_qty": 2,
  "stock_before": 3,
  "stock_after": 0,
  "sale_id": 321,
  "status": "COMPLETED",
  "processed_at": "2026-12-01T12:06:00+09:00"
}
```
입고 알림은 대상 식별자만 전달해도 된다. A가 Odoo에서 재조회한 발주 상세행·상품·누적 입고량·단가를 D가 비교한다. receipt_id·order_line_id의 실제 이벤트 매핑은 미확인이다. 추가 납품 일정을 확인하지 못하면 null. 기존 웹훅은 문자열 purchaseOrder,supplier,product,currency와 숫자 orderedQty,receivedQty,unitPrice로 계산하는 **독립 데모**다. 아래 P00014는 통합 시나리오의 신규 P00701과 다른 시험 발주다.

```json
{
  "kind": "RECEIPT",
  "event_id": "E1",
  "receipt_id": "IN1",
  "order_line_id": 141,
  "purchase_order": "P00014",
  "product_id": "CVS-001",
  "occurred_at": "2026-12-01T12:00:00+09:00"
}
```

```json
{
  "kind": "RECEIPT",
  "event_id": "E1",
  "receipt_id": "IN1",
  "order_line_id": 141,
  "purchase_order": "P00014",
  "product_id": "CVS-001",
  "occurred_at": "2026-12-01T12:00:00+09:00",
  "ordered_qty": 24,
  "received_qty": 18,
  "unit_cost": 950,
  "currency": "KRW",
  "shortage_qty": 6,
  "shortage_amount": 5700,
  "next_receipt_at": null,
  "status": "REVIEW_REQUIRED"
}
```
### DC-08 · 실행 기록 (각 워크플로 → D, WF-07)

단계별 1행. workflow_id는 WF 번호, stage는 노드/처리 단계, attempt는 최초 포함 시도 횟수(재시도=attempt−1)다. 관련된 product_id·supplier_id·batch_id·event_id·승인/주문 ID만 기록한다. 상태 전이·처리 시각·오류 코드·결과 식별자를 남기며 토큰·인증 헤더·비밀번호·전체 원문은 저장하지 않는다. 배치·상품·승인·업체 실행·이벤트·로그 기록은 FRD §8.4의 6개 Data Table 구성안을 따른다.

```json
{
  "run_id": "RUN1",
  "workflow_id": "WF-03",
  "stage": "record_draft",
  "batch_id": "B1",
  "supplier_id": 8,
  "approval_request_id": "A2",
  "revision": 2,
  "order_id": 701,
  "previous_state": "CREATING_DRAFT",
  "status": "COMPLETED",
  "processed_at": "2026-12-01T09:06:00+09:00",
  "attempt": 1,
  "error_code": null
}
```
### DC-09 · 운영 문의 (Form/Webhook ↔ C, WF-06 / FR-05·06)

상품이 없는 질문도 query_id로 완결되므로 별도 경계로 둔다. 기존 Router·RAG·Verifier를 재사용한다. ERP 수치 문의는 Odoo에서 조회한다. 근거 부족은 answer=null, status=REVIEW_REQUIRED, handoff_reason에 사유를 반환한다. 아래 응답의 인용은 Q2 검색 사례다.

```json
{
  "query_id": "Q2",
  "question": "부분 입고 시 무엇을 확인하나요?",
  "category": "RECEIPT"
}
```

```json
{
  "query_id": "Q2",
  "hits": [
    {
      "document_id": "IN",
      "chunk_id": "C2",
      "version": "demo",
      "document": "입고 지침",
      "clause": "2조",
      "text": "누적 입고량과 추가 납품 일정을 확인한다."
    }
  ]
}
```

```json
{
  "query_id": "Q2",
  "answer": "누적 입고량과 추가 납품 일정을 확인하세요.",
  "evidence": [
    {
      "document_id": "IN",
      "chunk_id": "C2",
      "version": "demo"
    }
  ],
  "status": "ANSWERED",
  "handoff_reason": null
}
```

### 개발자용 필드 규약

5절의 정상 객체에 표시한 키는 해당 메시지 유형에서 필수로 제안한다. 조건부 필드와 예외 결과는 아래 표를 따른다. JSON 숫자 중 DB PK·revision·attempt·승인 수량은 정수, 금액·집계 수량·비율은 유한 숫자다. bool과 숫자는 상호 대체하지 않는다.

| 경계 | 조건부 필드·타입 | 검증·책임 |
|---|---|---|
| DC-01 | months[]의 month 문자열·net_sales 숫자, had_stockout·sales_reconciled bool/null, history_days 정수/null. incoming_lines[]의 expected_at 시각·remaining_qty 숫자. open_drafts[]의 order_id 정수·purchase_order 문자열·supplier_id 정수·quantity 숫자 | A가 기준 시각과 평가 구간을 제공. 공급업체·납기·단가·통화·입고 미확인은 null로 보존하고 검토한다. 확정 입고와 기존 초안 합산 금지 |
| DC-02 | daily_demand·change_pct·target_stock·quantity·cost·unit_margin·margin_pct 계산 불가 시 null. anomalies 문자열 배열, reason 문자열/null. pre_arrival_risk bool/null | B가 원천 스냅샷과 함께 제공. 검토 상품은 수량·비용 null. 발주 불필요는 0. 판매가 0이면 마진율 null |
| DC-03·04·09 | query_id·document_id·chunk_id·version은 문자열. evidence·hits는 배열. 운영 문의에 product_id 불필요. 근거 없을 때 evidence=[], handoff_reason 문자열 | C가 검색 실패와 빈 검색을 구분. 문서·청크·버전 조합은 해당 질의의 검색 결과 안에 있어야 함 |
| DC-05-A/B/C | items는 배열. B에는 상품 코드·정수 quantity, C에는 서버가 산출한 supplier_id·quantity·unit_cost·cost·currency. excluded_items는 제외 SKU 배열. previous_successes는 업체·주문 ID·번호 배열, retry_suppliers는 업체 ID 배열, parent_request_id는 이전 요청 문자열/null | D가 EDIT를 적용해 새 화면을 제시하고 APPROVE 시 같은 내역만 승인. 0은 제외, 음수·소수는 거절. 기존 초안 제안에는 DC-01의 후보와 proposed_qty를 표시하고 신규 실행 목록에서 분리 |
| DC-06 | idempotency_key 문자열, order_id 정수/null, purchase_order 문자열/null. 신규 생성은 action=CREATE_DRAFT. 결과 불명 시 주문 ID·번호를 추정하지 않음 | 각 승인 행을 ERP 응답 또는 후속 원장 조회로 확인. 제안 전용 action은 쓰기 API로 전달하지 않음 |
| DC-07 | sale_id 정수/null, 실제 0개면 null. receipt_id 문자열, order_line_id 정수는 목표 매핑. next_receipt_at 시각/null. 실제 조회 전에는 받은 숫자로 결과를 만들지 않음 | A가 원장을 확인. 발생 시각과 처리 시각을 분리. 이미 완료된 사건은 기존 결과 참조 |
| DC-08 | run_id·workflow_id·stage·status·processed_at 필수. previous_state·error_code는 문자열/null. 상관 ID는 관련 실행에만 포함 | D가 실행 결과별 최소 기록. 알림 재시도에 ERP 쓰기 단계가 따라가지 않도록 분리 |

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

**신규 매핑 검증 대상.** product.name은 조회 코드에서 확인했다. 공급업체 표시명, KRW 코드, 미확정 초안 상세와 입고 식별자·추가 납품 일정은 현 API 반환값으로 단정하지 않는다. 공급행의 회사 통화 일치 검사만으로 KRW를 보장할 수 없다. 실제 통화와 환산 단위를 확인한 뒤 접점별로 투영한다.

### v0.4 소비자 변경 사항 (PROPOSED)

기존 product_id·quantity·cost·reason은 유지한다. DC-05의 기존 단일 요청은 A/B/C로 분리한다. B의 quantity는 희망 수량, C·DC-06에서는 최종 승인 수량이다. 기존 evidence 문자열은 DC-03 검색에 연결되는 {document_id,chunk_id,version} 배열로 바꾼다. DC-06 idempotency_key의 **의미**가 승인 버전별에서 원 배치·업체별로 바뀐다. DC-07 quantity는 판매 요청에서만 쓰고 결과에 actual_qty를 추가한다. DC-08의 기존 WF 번호 stage는 workflow_id로 옮기고 stage에 처리 단계를 기록한다. 추가 필드의 예시는 5절을 따른다.

## 7. 인수용 예외 Mock

아래 각 줄은 5절의 기준 메시지를 재사용하는 **독립 테스트 벡터**다. input은 해당 접점의 변경 필드·시험 조건, expected는 확인할 출력의 부분집합이다. 독립 실행용 전체 HTTP body가 아니다. 상태와 사유 코드는 8절을 따른다. 기존 FRD와 같은 검증은 T 번호를 재사용하며 확장 사례는 실제 통과 기록과 구분한다.

**0개 수정 / T-11·05 확장**

```json
{"input":{"items":[{"product_id":"CVS-001","quantity":0},{"product_id":"CVS-002","quantity":12}]},"expected":{"excluded_items":["CVS-001"],"execution_products":["CVS-002"],"validate_multiple_for_zero":false}}
```

**전 상품 제외 / T-10·11 확장**

```json
{"input":{"items":[{"product_id":"CVS-001","quantity":0}]},"expected":{"batch_state":"ALL_EXCLUDED","excluded_items":["CVS-001"],"items":[],"odoo_writes":0}}
```

**v0.6 확장 시험 — 기존 초안·원화 단가 (T-10·11·13·14 연계)**

아래 값은 독립적인 시험 벡터다. 상태·사유 코드 철자는 PROPOSED이며 업무 결과는 PM-12~15를 따른다.

```json
[
  {"input":{"order_id":610,"current_qty":12,"proposed_qty":30,"decision":"APPROVE"},"expected":{"delta_qty":18,"status":"MANUAL_UPDATE_PENDING","odoo_writes":0}},
  {"input":{"order_ids":[610,611],"current_qty_each":[12,12],"target_qty":30},"expected":{"open_qty_total":24,"delta_qty":6,"status":"REVIEW_REQUIRED","auto_selected_order":null,"odoo_writes":0}},
  {"input":{"order_id":610,"current_qty":12,"submitted_qty":0},"expected":{"excluded":true,"existing_qty":12,"show_existing_order":true,"odoo_writes":0}},
  {"input":{"currency":"KRW","unit_cost":950.5,"quantity":24},"expected":{"source_unit_cost":950.5,"status":"REVIEW_REQUIRED","reason":"FRACTIONAL_KRW_PRICE","eligible_for_approval":false,"odoo_writes":0}}
]
```

**기존 초안 / T-13·17 확장**

```json
{"input":{"open_drafts":[{"order_id":610,"purchase_order":"P00610","supplier_id":8,"quantity":12}],"incoming":6},"expected":{"action":"PROPOSE_EXISTING_CHANGE","order_id":610,"supplier_id":8,"current_qty":12,"proposed_qty":30,"odoo_writes":0,"incoming":6}}
```

**부분 성공 뒤 재승인 / T-13·17**

```json
{"input":{"batch_id":"B1","previous_request":"A2","supplier_results":[{"supplier_id":8,"status":"COMPLETED","order_id":701},{"supplier_id":9,"status":"FAILED","order_id":null}]},"expected":{"batch_id":"B1","approval_request_id":"A3","revision":3,"parent_request_id":"A2","previous_successes":[{"supplier_id":8,"order_id":701,"purchase_order":"P00701"}],"retry_suppliers":[9],"idempotency_key":"S1/B1/9"}}
```

**제출·쓰기 만료 경계 / T-12**

```json
{"input":{"expires_at":"2026-12-01T09:30:00+09:00","cases":[["09:30:00",null],["09:29:59","09:30:00"]]},"expected":{"timezone":"Asia/Seoul","new_orders":[0,0],"error_code":"APPROVAL_EXPIRED"}}
```

**승인 뒤 단가 변경 / T-14**

```json
{"input":{"approved_qty":24,"approved_price":950,"current_price":1000},"expected":{"previous_cost":22800,"new_cost":24000,"batch_state":"WAITING_APPROVAL","new_orders":0}}
```

**반올림 전 변화율 / T-08**

```json
{"input":{"previous_daily":10,"current_daily":[13,7,12.999,7.001],"other_checks":"PASS"},"expected":{"anomalies":[["SURGE"],["DROP"],[],[]],"continue_calculation":true}}
```

**추천량 초과 / T-11·05**

```json
{"input":{"recommended_qty":30,"quantity":36,"unit_cost":950,"minimum":12,"multiple":6},"expected":{"cost":34200,"incremental_cost":5700,"extra_units":6,"show_stock_warning":true,"require_confirmation":true}}
```

**판매 재수신 / T-09·13**

```json
{"input":{"event_id":"E2","known_sale_id":321},"expected":{"status":"SKIPPED","sale_id":321,"new_sales":0,"inventory_change":0}}
```

**부분 판매 / T-09 확장**

```json
{"input":{"event_id":"E2","quantity":5,"stock_before":3},"expected":{"actual_qty":3,"unmet_qty":2,"stock_after":0,"net_sales_increment":3}}
```

**입고 전 품절 / T-06 확장**

```json
{"input":{"available":4,"daily_demand":10,"days_until_first_receipt":1,"incoming":20},"expected":{"pre_arrival_risk":true,"units_short_before_arrival":6}}
```

**추천 0건 / FR-09·T-04**

```json
{"input":{"recommended":0,"no_order":30,"review":0,"read_failed":0},"expected":{"report_state":"NO_ORDER_REQUIRED","send_discord":true}}
```

**전부 검토 / FR-09·T-07**

```json
{"input":{"recommended":0,"no_order":0,"review":30,"read_failed":0,"reason_counts":{"STOCKOUT_UNKNOWN":30}},"expected":{"report_state":"REVIEW_REQUIRED","send_discord":true,"include_reasons":true}}
```

**상품 없는 문의 / FR-05·T-18 확장**

```json
{"input":{"query_id":"Q2","category":"RECEIPT","question":"부분 입고 시 무엇을 확인하나요?"},"expected":{"query_id":"Q2","status":"ANSWERED","evidence":[{"document_id":"IN","chunk_id":"C2","version":"demo"}]}}
```

**인용 불일치 / T-18**

```json
{"input":{"query_id":"Q1","retrieved_chunk":"C1","cited_chunk":"C9","retry_count":1},"expected":{"verdict":"REVIEW_REQUIRED","evidence":[],"handoff_reason":"INVALID_CITATION"}}
```

**조회 실패와 정상값 / T-15·16·FR-09**

```json
{"input":{"cases":[{"read_failed":1,"no_order":29},{"read_failed":30,"no_order":0}]},"expected":{"report_states":["PARTIAL_READ_FAILURE","READ_FAILED"],"send_discord":true}}
```

**쓰기 응답 유실 / T-17**

```json
{"input":{"idempotency_key":"S1/B1/8","status":"WRITE_UNCERTAIN"},"expected":{"retry_suppliers":[],"lookup_existing":true,"new_orders_before_lookup":0}}
```

**재고 0 / T-09**

```json
{"input":{"quantity":5,"stock_before":0},"expected":{"actual_qty":0,"unmet_qty":5,"sale_id":null,"stock_after":0}}
```

**검색 결과 없음·장애 / T-18**

```json
{"input":{"cases":["SUCCESS_EMPTY","SERVICE_FAILURE"]},"expected":{"outputs":[{"query_id":"Q3","hits":[]},{"workflow_id":"WF-06","stage":"search","status":"FAILED","error_code":"RAG_READ_FAILED"}],"handoff":true}}
```

**품절·이력·기준 0·통화 / T-07·08**

```json
{"input":{"cases":["STOCKOUT_HISTORY","STOCKOUT_UNKNOWN","INSUFFICIENT_HISTORY","ZERO_BASE","CURRENCY_UNKNOWN","NON_KRW"]},"expected":{"status":"REVIEW_REQUIRED","quantity":null,"cost":null}}
```

**미인증·거절·중복 승인 / T-12·13·19**

```json
{"input":{"cases":["UNAUTHENTICATED","REJECT","REPLAY_AFTER_SUCCESS"]},"expected":{"new_orders":[0,0,0],"results":["AUTH_FAILED","REJECTED","EXISTING_ORDER_701"]}}
```

**입고 검산·입력 오류 / T-01·02**

```json
{"input":{"valid":[24,18,950],"invalid":{"orderedQty":-1}},"expected":{"shortage_qty":6,"shortage_amount":5700,"invalid_http":400}}
```

**Discord 장애 / T-20**

```json
{"input":{"workflow_id":"WF-02","stage":"notify","error_code":"DISCORD_SEND_FAILED","attempt":1},"expected":{"retry_delivery_only":true,"max_retries":2,"new_orders":0}}
```

**재고 충분·판매 급감 / T-03·04**

```json
{"input":{"cases":[{"daily_demand":10,"lead_days":2,"available":40,"incoming":0},{"previous_daily":10,"last_daily":5,"lead_days":2,"available":0,"incoming":0,"multiple":6,"minimum":12,"unit_cost":950}]},"expected":{"first":{"status":"NO_ORDER_REQUIRED","quantity":0,"cost":0},"second":{"anomalies":["DROP"],"daily_demand":6.5,"target_stock":26,"quantity":30,"cost":28500}}}
```

## 8. 상태 전이와 복구 계약

상태명 중 ALL_EXCLUDED, PARTIAL_SUCCESS, PARTIAL_READ_FAILURE, READ_FAILED, PROPOSE_EXISTING_CHANGE는 PROPOSED다. 각각 담당자 전량 제외, 업체 일부 성공, 조회 일부/전체 실패, 기존 초안 제안의 구분에 쓴다.

| 상태의 주체 | 입력·전이 | 결과와 후속 처리 |
|---|---|---|
| 상품 | 검사 통과 → RECOMMENDED 또는 NO_ORDER_REQUIRED. 품절·자료 부족·통화 오류 → REVIEW_REQUIRED | 검토 사유와 이상징후를 별도 저장. open_drafts가 있으면 제안만 표시하고 신규 쓰기에서 제외 |
| 일일 보고 | 상품별 추천·불필요·검토·조회 실패 수와 사유 집계 | 전체 조회 성공이면서 모두 불필요일 때만 NO_ORDER_REQUIRED. 검토가 섞이면 사유 포함. 조회 실패는 일부/전체로 나눠 보고하며 정상 0으로 채우지 않음 |
| 배치 | RECEIVED → ANALYZING → WAITING_APPROVAL. 거절 REJECTED, 만료 EXPIRED. 전량 0은 ALL_EXCLUDED | 승인 C에 양수 행만 남김. 검토·제외·기존 초안 제안 목록을 분리. 인증 실패는 배치 전이 없이 로그에 기록 |
| 승인·배치 | APPROVED → CREATING_DRAFT → 전체 확인 시 COMPLETED. 승인 내용 변경은 새 revision으로 WAITING_APPROVAL | Form 및 신규 쓰기 직전에 서버 시각 ≥ expires_at이면 차단. 이미 생성된 주문 번호 조회는 허용 |
| 업체 실행 | 성공 COMPLETED, 확인된 실패 FAILED, 응답 유실 WRITE_UNCERTAIN | 일부 성공이면 배치 PARTIAL_SUCCESS. 성공 건은 새 요청 previous_successes로 연결하고 제외. 불명은 조회 후 성공이면 기존 ID, 미생성이 확인되면 실패 업체 재승인. 불확실하면 보류 |
| 워크플로 실행 | OK / FAILED / SKIPPED / REVIEW_REQUIRED / WRITE_UNCERTAIN | 중복 입고·판매는 처리 완료 확인 후 SKIPPED. 인증 실패는 무재시도, 일시 조회 장애는 간격 증가·최대 2회 재시도. Discord는 송신만 최대 2회, AI 재검증은 최대 1회 |

### 데이터 변경 및 예외 확인 기준

• ERP 읽기 실패 → DC-08의 ODOO_READ_FAILED 또는 INVENTORY_READ_FAILED. 인증은 AUTH_FAILED, 배치 매핑은 STORE_MAPPING_INVALID.  
• proposed_qty는 최종 목표량이다. 차이는 표시용이며 중복 가산하지 않는다. 서로 다른 발주 단위는 검증된 공통 단위로 환산할 수 있을 때만 합산한다. 비교할 수 없는 수량은 단위별로 표시해 담당자가 확인한다.  
• 입고 초과 시 데모는 excessQty와 절대 차이 금액을 반환한다. 운영용 DC-07은 수량·단가를 보존해 부족·초과를 구별한다.

## 9. 문서·코드 영향과 기술 검증

| 근거 파일·기능 | VERIFIED 또는 CONFLICT | 필요한 후속 작업 |
|---|---|---|
| data-contract-v0.4.md DC-01·05·06·07 | 품절 시작일 9월, 요청 버전 포함 실행 키, 화면·제출 혼합, 판매 요청량 중심 | v0.5 소비자는 10월 시작·별도 승인 메시지·버전 독립 키·실판매량 사용 |
| PRD.md §2·4 / FRD.md FR-04·07·09, WF 설계서 §3~6 | 초안 생성·승인 원칙은 일치. 0개 제외·기존 초안 제안·업체별 재승인·0건 보고의 상세 분기 보완 필요 | 상품·업체별 상태, 재승인·변경 제안 UI와 보고 집계 반영 |
| addons/store_overview/replenishment.py:103~185 / workflows/odoo-approval.json | 승인 토큰 2시간·만료 초과 비교, 계산 수량 일치·상품 단건, 미확정 초안 충돌. 목표는 정확히 30분·수정 수량·업체별 실행 | 승인자 인증, 최신 승인값 비교, 중복 키·잠금·복구, 기존 초안 읽기·표시 검증 |
| src/recommendation.mjs, src/mock-sales.mjs / workflows/odoo-recommendation.json | 현 계산의 품절 경고 및 월 집계. 실제 POS의 품절 증빙과 거래 없는 날 구분 필요 | 서울 월 경계, 무거래일·반품·KRW 확인, 입고 시각별 위험, 세 상태 시험 |
| workflows/odoo-discord-recommendation.json / scripts/build-workflow.mjs | 추천 0행이면 요약 노드 출력 없음 | 0건/검토/읽기 실패도 보고하는 경로 및 예약 실행 확인 |
| workflows/n8n-purchase-order-demo.json / FRD FR-02·08 | 현재 데모는 입력만 검산. 실입고 자동 전달 및 누적량 조회는 미확인 | 자동 이벤트 가능 여부, 수동 대체, 실제 발주 행·입고 ID 매핑 확인 |
| FRD §6·8, WF-01·05~07 | pgvector 검색 설정, Data Table 고유 제약·경합, 판매 event_id 영속 위치 미확인 | 조회 성능보다 근거 대조·무근거 이관을 우선 시험. 단일 판매 경로에서 원장 반영 직후 장애·복구 및 중복 입고 시험 |

위 항목은 문서 대조 결과와 구현 과제다. Odoo·n8n 배포 상태, 실제 DB·POS 식별값, 품절 원장을 이 작업에서 실조회하지 않았다.

## 10. 남은 기술 검증 · 미실행

U1~U4의 업무 결정은 PM-12~15에 반영했다. 아래 표는 개발팀의 구현·통합 확인 목록이다. 담당은 기존 역할 기준 제안이다.

| 우선순위 | 담당 | 확인 대상 | 통과 증거 |
|---|---|---|---|
| 1 | A·D | Odoo 미확정 주문 상태 필터, 주문·행 ID, 점포·업체·상품·단위 매핑 | 단일 12개, 복수 12+12개, 조회 실패를 구분한다. 복수 후보 전체가 표시되고 초안은 확정 입고 합계에서 빠진다. |
| 2 | B·D | 수동 반영 대기와 0개 제외 경로 | 승인 이력에 12→30(+18)이 기록된다. 승인 직후 원장 수량은 12개이고 신규 주문은 0건이다. 0개로 제외했을 때도 기존 주문 안내가 남는다. |
| 3 | A·B·D | KRW 원천 정밀도, 표시·저장 시점의 반올림, 승인 직전 가격 재조회 | 정수 950×24의 화면·승인·원장 금액이 모두 22,800원이다. 원천 950.5를 읽으면 원값을 보존하고 자동 승인·쓰기 대상에서 제외한다. |
| 4 | A·D | 지정 승인자, 30분 경계, 업체별 멱등 키·동시성·응답 유실 | 미인증·만료 후 신규 쓰기 0건. 같은 업체 요청 두 건에 같은 주문 ID. 부분 실패 뒤 새 승인에도 성공 업체 ID가 유지된다. |
| 5 | A·B | 지정 DB·회사·POS, 판매/반품 대조, 품절 두 달, 확정 입고 잔량 | 점포 불일치는 전체 중단, 상품 자료 누락은 개별 검토. 추천 30개·24개 승인 사례를 재현한다. |
| 6 | A·D | 판매 이벤트 ID 영속화, 부분 판매, 자동·수동 입고 통지 | ERP 쓰기 직후 장애에도 원장을 먼저 확인한다. 동일 판매·입고를 재반영하지 않고 누적 입고량을 중복 합산하지 않는다. |
| 7 | C·D | RAG 인용 대조, 09시 배치, Discord 보고·재시도 | 다른 청크 인용은 재검증 후 이관한다. 정상 0건·검토·조회 실패를 구분해 보고하며 알림 재시도는 ERP 쓰기를 반복하지 않는다. |

실점포 품절 원장, 다점포 관리, FR-10 유행 보정은 후속 범위다. 고정 발주 방식 비교는 PRD §5·FRD §10을 따른다.
## 11. 검수 범위

통합 예시에서 직전 두 월 일평균은 15와 300/31, 목표 재고 54, 기본 필요량 28, 묶음 적용 후 30개다. 단가 950원에서 추천 28,500원, 최종 24개 승인·초안 22,800원이다. Q1 인용은 POL/demo/C1에 연결되고, 최종 주문 701은 실행 로그에 남는다. 7절은 FRD의 기존 시험과 추가 경계를 연결한 기대 결과다. 실제 합격 여부는 별도 실행 결과서에 기록한다.
