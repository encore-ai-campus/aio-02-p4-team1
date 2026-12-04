// 슬래시 명령 등록 — 서버(길드) 단위로 등록한다 (전역 등록은 반영에 최대 1시간)
// 실행: node commands.mjs   (DISCORD_BOT_TOKEN · DISCORD_APPLICATION_ID · DISCORD_GUILD_ID 필요)
//
// 증분 1 은 /문의 만 등록했다 (D-02 4절). 증분 3: /발주점검 (D-13 25단계) · /근거 (21단계 F-055 — 상품 자동완성 API-004) · /정책 (35단계 D-16 — SCR-110 · N-29, 하위 명령 조회 · 변경 · 2026-12-04 상품 · 날씨).
// 명령 이름 · 설명 · 옵션은 P-06 SCR-202 를 따른다. 응답 문구는 여기 두지 않는다 — n8n(D-11 고정 문구)이 낸다.
import { REST, Routes, SlashCommandBuilder } from 'discord.js';

// /정책 조회 영역 선택지 = policy_item.area (sql/02_seed_policy.sql)
const AREAS = ['재고 정책', '발주 정책', '소비기한 정책', '수요 예측', '최적화 전략', '예산 정책', '예외 정책', '외부 환경', '승인', '운영', '대화', 'AI 사용'];

export const commands = [
  new SlashCommandBuilder()
    .setName('문의')
    .setDescription('매장 운영 · 규정 · 현황을 묻습니다. 답변은 스레드로 옵니다.')
    .addStringOption((o) =>
      o.setName('질문').setDescription('물어볼 내용').setRequired(true).setMaxLength(1000),
    ),
  new SlashCommandBuilder()
    .setName('발주점검')
    .setDescription('지금 바로 발주 점검을 시작합니다. 계획은 이 채널에 올라옵니다.'),
  new SlashCommandBuilder()
    .setName('근거')
    .setDescription('상품 하나의 추천 근거와 후보 수량별 손익을 봅니다. 나에게만 보입니다.')
    .addStringOption((o) =>
      o.setName('상품').setDescription('상품 이름 일부 · 코드').setRequired(true).setAutocomplete(true).setMaxLength(100),
    ),
  new SlashCommandBuilder()
    .setName('정책')
    .setDescription('운영 정책을 조회하거나 바꿉니다. 나에게만 보입니다.')
    .addSubcommand((s) =>
      s.setName('조회').setDescription('정책 값을 봅니다(누구나)')
        .addStringOption((o) => o.setName('영역').setDescription('정책 묶음').setRequired(false)
          .addChoices(...AREAS.map((a) => ({ name: a, value: a }))))
        .addStringOption((o) => o.setName('항목').setDescription('항목 이름 일부 (예: 목표 재고 보유 기간)').setRequired(false).setAutocomplete(true).setMaxLength(50))
        .addStringOption((o) => o.setName('카테고리').setDescription('카테고리 이름 — 비우면 매장 전체').setRequired(false).setAutocomplete(true).setMaxLength(50)),
    )
    .addSubcommand((s) =>
      s.setName('변경').setDescription('정책 값을 바꿉니다(점주 · 지정 승인자, 확인 버튼을 눌러야 반영)')
        .addStringOption((o) => o.setName('항목').setDescription('항목 이름 (예: 목표 재고 보유 기간)').setRequired(true).setAutocomplete(true).setMaxLength(50))
        .addStringOption((o) => o.setName('값').setDescription('새 값 (예: 2 · 켜기 · 09:30)').setRequired(true).setMaxLength(30))
        .addStringOption((o) => o.setName('카테고리').setDescription('카테고리 이름 — 비우면 매장 전체').setRequired(false).setAutocomplete(true).setMaxLength(50)),
    )
    // 2026-12-04 /정책 고도화 — 상품별 발주 규칙(product_order_rule) · 날씨 보정 규칙(weather_rule). 항목 · 값을 비우면 조회, 다 주면 변경 요청(확인 버튼)
    .addSubcommand((s) =>
      s.setName('상품').setDescription('상품별 발주 단위 · 최대 발주량을 보거나 바꿉니다(바꾸기는 점주 · 지정 승인자)')
        .addStringOption((o) => o.setName('상품').setDescription('상품 이름 일부 · 코드').setRequired(true).setAutocomplete(true).setMaxLength(100))
        .addStringOption((o) => o.setName('항목').setDescription('바꿀 항목 — 비우면 조회').setRequired(false)
          .addChoices({ name: '발주 단위', value: 'order_multiple' }, { name: '최대 발주량', value: 'max_order_qty' }))
        .addStringOption((o) => o.setName('값').setDescription('새 값 (예: 6 · 최대 발주량을 없애려면 없음)').setRequired(false).setMaxLength(10)),
    )
    .addSubcommand((s) =>
      s.setName('날씨').setDescription('날씨 보정 규칙을 보거나 바꿉니다(바꾸기는 점주 · 지정 승인자)')
        .addStringOption((o) => o.setName('규칙').setDescription('규칙 — 비우면 전체 목록').setRequired(false).setAutocomplete(true).setMaxLength(20))
        .addStringOption((o) => o.setName('항목').setDescription('바꿀 항목 — 비우면 조회').setRequired(false)
          .addChoices({ name: '보정률(%)', value: 'adjust_pct' }, { name: '기준값', value: 'threshold' }, { name: '사용', value: 'active' }))
        .addStringOption((o) => o.setName('값').setDescription('새 값 (예: 15 · -10 · 30 · 사용 · 안 씀)').setRequired(false).setMaxLength(10)),
    ),
].map((c) => c.toJSON());

const isMain = (process.argv[1] || '').endsWith('commands.mjs');

if (isMain) {
  const need = ['DISCORD_BOT_TOKEN', 'DISCORD_APPLICATION_ID', 'DISCORD_GUILD_ID'];
  const miss = need.filter((k) => !process.env[k]);
  if (miss.length) {
    console.error(`환경변수 없음: ${miss.join(', ')}`);
    process.exit(2);
  }
  const rest = new REST({ version: '10' }).setToken(process.env.DISCORD_BOT_TOKEN);
  const res = await rest.put(
    Routes.applicationGuildCommands(process.env.DISCORD_APPLICATION_ID, process.env.DISCORD_GUILD_ID),
    { body: commands },
  );
  console.log(`등록 완료: ${res.map((c) => '/' + c.name).join(' ')}`);
}
