# Discord 발주 승인 연결

## Discord 등록

1. Discord Developer Portal에서 ERPilot 애플리케이션과 봇을 생성합니다.
2. 봇을 데모 서버에 설치하고 발주 알림 채널에서 채널 보기와 메시지 보내기 권한을 부여합니다.
3. Discord 개발자 모드를 켜고 담당자 계정의 사용자 ID와 알림 채널 ID를 복사합니다.
4. 봇 토큰은 로컬 비밀 설정의 `ERPILOT_DISCORD_BOT_TOKEN`에 저장합니다. 승인 담당자 ID와 채널 ID는 각각 `ERPILOT_DISCORD_APPROVER_ID`, `ERPILOT_DISCORD_CHANNEL_ID`로 설정합니다.

## 구현 흐름

- n8n이 Odoo에서 추천 목록을 가져오면 봇이 승인, 거절, 수량 수정 버튼이 달린 메시지를 보냅니다. 봇은 Discord Gateway에 연결해 버튼과 모달 제출을 받습니다.
- 버튼과 모달 모두 이벤트의 Discord 사용자 ID와 채널 ID를 허용 목록에 대조합니다. 승인 대상은 메시지와 연결된 만료 가능한 배치 ID로 조회합니다. Odoo 승인 토큰은 서버에 보관합니다.
- 수량 수정은 검토 중인 배치에만 적용합니다. 최소 발주량과 발주 단위를 검증하고 최신 단가로 다시 계산한 뒤, 수정된 수량과 금액으로 다시 승인받습니다.
- 승인 이벤트는 인증된 내부 경로로 n8n에 전달합니다. Odoo에서 재고, 입고 예정, 단가를 재확인해 초안만 생성합니다. 중복 요청은 기존 초안으로 연결하고, 거절된 배치는 닫습니다.
- 현재 Odoo 승인 API는 원래 추천 수량만 받습니다. 수정 수량을 지원하려면 재검증한 수량과 금액을 새 승인 요청에 묶도록 확장해야 합니다.

공식 문서: [Discord 상호작용](https://docs.discord.com/developers/interactions/receiving-and-responding), [메시지와 모달 컴포넌트](https://docs.discord.com/developers/components/reference).
