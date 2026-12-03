<!-- D-11 5절 · rag 경로 사용자 메시지 틀 · v0.2 — n8n 표현식이 그대로 들어간다(빌드가 "=" 뒤에 주입). 규칙은 system.md 로 옮겼다 -->
[오늘] {{ $json.today }}
[앞 대화]
{{ $json.history_text || '(없음)' }}

[근거]
{{ $json.context }}

[질문]
{{ $json.message }}
