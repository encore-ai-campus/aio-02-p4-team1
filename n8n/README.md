# n8n/ — 워크플로우 정본과 배포 도구

> 이 프로젝트는 **n8n 구현 트랙**이다. 규약 정본은 `100.LLM-Agent-Framework-0.1/n8n-track/README.md`,
> 실행 순서는 `100.LLM-Agent-Framework-0.1/framework-prompts/n8n/phase3-구현-n8n.md` · `phase4-검수-n8n.md` 다.

**정본은 `workflows/src/*.json` 이다. n8n 화면이 아니다.** 화면에서 고쳤으면 `pull` 로 받아 검토한 뒤 src 에 반영한다.

```bash
python n8n/tools/n8nctl.py check                 # 규약 · G-A3 · G-A4 · 상한 — FAIL 0 이어야 배포한다
python n8n/tools/n8nctl.py check --design        # + D-12 N-NN · D-10 TOOL-NNN 대조 (D-16)
python n8n/tools/n8nctl.py deploy --env dev      # API 배포 (의존 순서 · ID 치환 · lock 기록)
python n8n/tools/n8nctl.py build  --env dev      # dist/dev/*.json — 화면 Import from File 용
python n8n/tools/n8nctl.py lock   --env dev key=ID   # 수동 import 후 ID 기록 -> build 다시
python n8n/tools/n8nctl.py pull   --env dev      # 인스턴스 -> pull/dev/ (src 를 덮어쓰지 않는다)
python n8n/tools/n8nctl.py handoff --env prod    # 실행 인벤토리 -> dist/prod/handoff.md (05.리포트/n8n-실행가이드.md 의 근거)
python n8n/tools/n8nctl.py call <key> --json '{..}' [--files "data/raw/*.md"]
                                                 # 웹훅 워크플로우(측정 · 평가 · 적재 · debug) 실행 -> runs/<env>/<key>_<시각>.json
```

| 파일 | 내용 | 비밀값 |
|---|---|---|
| `manifest.json` | 워크플로우 목록 · role · envs · activate · session_fields(G-A3) | 없음 |
| `env/<env>.json` | vars(모델 · 상한) · credential ID 와 이름 | **없음 — 키는 n8n credential 에만** |
| `env/<env>.lock.json` | 배포된 워크플로우 ID | 없음 (커밋한다) |
| `workflows/src/` | 마커(`@@PROMPT` · `@@VAR` · `@@WF` · `@@CRED`)로 쓴 정본 | 없음 |
| `dist/<env>/` | build 결과 | 없음 |
| `eval/` | 평가셋 · 평가 결과 | 실데이터 금지 |
