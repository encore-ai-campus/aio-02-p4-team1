// 슬래시 명령 등록 — 서버(길드) 단위로 등록한다 (전역 등록은 반영에 최대 1시간)
// 실행: node commands.mjs   (DISCORD_BOT_TOKEN · DISCORD_APPLICATION_ID · DISCORD_GUILD_ID 필요)
//
// 증분 1 은 /문의 만 등록했다 (D-02 4절). 증분 3: /발주점검 (D-13 25단계) · /근거 (21단계 F-055 — 상품 자동완성 API-004). /정책 은 그 흐름을 order_main 에 연결할 때 추가한다.
// 명령 이름 · 설명 · 옵션은 P-06 SCR-202 를 따른다. 응답 문구는 여기 두지 않는다 — n8n(D-11 고정 문구)이 낸다.
import { REST, Routes, SlashCommandBuilder } from 'discord.js';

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
