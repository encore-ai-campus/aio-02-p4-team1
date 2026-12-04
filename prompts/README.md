# prompts/ — 에이전트 런타임 프롬프트 (제품 자산)

> **이 폴더는 제품의 일부다.** 프레임워크 실행 프롬프트는 `100.LLM-Agent-Framework-0.1/framework-prompts/` 에 있다.

| 파일 | 역할 | 대응 산출물 |
|------|------|------------|
| `system.md` | 페르소나 · 행동 규칙 · 금지 표현 · 이관 조건 | D-11 프롬프트명세서 (생성은 D-14) |
| `classify.md` | 경로 분류 지시문 (구조화 출력) | P-03 · D-11 |
| `context_tmpl.md` | 검색·조회 결과를 LLM에 넣는 형식 | D-11 · D-08 |
| `agent_db.md` | db 경로 Agent 툴 사용 규칙(system.md 뒤) | D-11 R-3 |
| `agent_compound.md` | compound 경로 2단 질의 규칙(system.md 뒤) | D-11 R-4 |
| `explain.md` | 발주 AI 설명(F-013) | D-11 R-6 |
| `report_summary.md` | 일일 보고 요약(F-037) | D-11 R-11 |

**변경 시 반드시 D-11 프롬프트명세서 6절의 변경 이력에 기록한다.** 프롬프트 한 줄이 답변 품질과 규제 준수를 바꾸며, **바꿔도 화면상 아무 변화가 없다.**
