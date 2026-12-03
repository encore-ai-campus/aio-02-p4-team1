// 편AI점 Discord 봇 — 중계만 한다.
//
//   Discord 이벤트 -> 상호작용 봉투 v1 (D-02 1절) -> n8n 진입 웹훅 (Header Auth X-Pyeon-Bot-Token)
//
// 이 봇이 하지 않는 것 (D-02 1절): 채널 판정 · 권한 판정 · 입력 해석 · 응답 문구 작성.
// 봇이 하는 응답은 3초 안의 지연 응답(type 5 · 6)뿐이다. 결과 메시지는 n8n 이 Discord REST 로 보낸다.
//
// 어느 웹훅으로 보낼지는 "명령 이름 / 스레드의 부모 채널"로만 정한다 — 처리 흐름 판단이 아니라 주소 선택이다.
//   /문의 · QnA 채널 스레드의 일반 메시지   -> /webhook/pyeon/qna    (API-002, 증분 1)
//   /발주점검 · 버튼 · 선택 · 입력창 · 계획 스레드 -> /webhook/pyeon/order (API-003, 증분 3)
//
// 환경변수: DISCORD_BOT_TOKEN · N8N_INTERNAL_URL(기본 http://n8n:5678) · BOT_WEBHOOK_TOKEN
//           QNA_CHANNEL_ID · ORDER_CHANNEL_ID (스레드 메시지를 어느 웹훅으로 보낼지 — 비면 QnA 로 본다)
import { Client, Events, GatewayIntentBits, Partials, PermissionFlagsBits } from 'discord.js';

const env = (k, d) => process.env[k] || d;
const N8N = env('N8N_INTERNAL_URL', 'http://n8n:5678').replace(/\/$/, '');
const BOT_TOKEN_HEADER = 'X-Pyeon-Bot-Token';
const QNA_CHANNEL_ID = env('QNA_CHANNEL_ID', '');
const ORDER_CHANNEL_ID = env('ORDER_CHANNEL_ID', '');
const TIMEOUT_MS = 10_000;

for (const k of ['DISCORD_BOT_TOKEN', 'BOT_WEBHOOK_TOKEN']) {
  if (!process.env[k]) {
    console.error(`환경변수 없음: ${k}`);
    process.exit(2);
  }
}

// 시각은 ISO 8601 +09:00 (D-02 공통 사항)
function kstNow() {
  const d = new Date(Date.now() + 9 * 3600_000);
  return d.toISOString().replace('Z', '+09:00').replace(/\.\d{3}/, '');
}

function baseEnvelope(src) {
  return {
    v: 1,
    request_id: src.id,
    kind: null,
    name: null,
    options: {},
    values: [],
    fields: {},
    text: null,
    user: { id: src.user?.id ?? src.author?.id, display_name: src.member?.displayName ?? src.user?.globalName ?? src.user?.username ?? src.author?.username },
    member_permissions: src.memberPermissions ? String(src.memberPermissions.bitfield) : null,
    guild_id: src.guildId,
    channel_id: src.channelId,
    parent_channel_id: src.channel?.isThread?.() ? src.channel.parentId : null,
    message_id: src.message?.id ?? null,
    interaction: null,
    can_approve: false,
    received_at: kstNow(),
  };
}

// 승인 권한(F-045) — 발주 채널 열람 권한을 discord.js 로 계산해 봉투에 싣는다(D-10 3.3절). 확인하지 못하면 false(차단)
function canApprove(it) {
  try {
    return Boolean(it.channel && it.member && it.channel.permissionsFor(it.member)?.has(PermissionFlagsBits.ViewChannel));
  } catch {
    return false;
  }
}

async function relay(path, envelope) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(`${N8N}/webhook/${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', [BOT_TOKEN_HEADER]: process.env.BOT_WEBHOOK_TOKEN },
      body: JSON.stringify(envelope),
      signal: ctl.signal,
    });
    // 409 DUPLICATE_REQUEST 는 무시한다 (D-02 공통 에러 코드). 그 밖의 실패는 로그만 — 재시도하지 않는다
    if (!res.ok && res.status !== 409) console.error(`[relay] ${path} ${res.status} request_id=${envelope.request_id}`);
    return res.status;
  } catch (e) {
    console.error(`[relay] ${path} 실패 request_id=${envelope.request_id}: ${e.name}`);
    return 0;
  } finally {
    clearTimeout(t);
  }
}

function webhookForChannel(parentId) {
  if (ORDER_CHANNEL_ID && parentId === ORDER_CHANNEL_ID) return 'pyeon/order';
  if (!QNA_CHANNEL_ID || parentId === QNA_CHANNEL_ID) return 'pyeon/qna';
  return null;
}

const client = new Client({
  intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildMessages, GatewayIntentBits.MessageContent],
  partials: [Partials.Channel],
});

client.once(Events.ClientReady, (c) => {
  console.log(`[ready] ${c.user.tag} · n8n=${N8N} · qna=${QNA_CHANNEL_ID || '(미설정 — 모든 채널)'}`);
});

// 슬래시 명령 — 3초 안에 지연 응답(type 5)을 먼저 한다. 결과는 n8n 이 @original 을 고쳐서 낸다
client.on(Events.InteractionCreate, async (it) => {
  // 버튼 — custom_id 를 그대로 name 에 넣는다(D-02 2절). 3초 안에 type 6(지연 갱신)으로 접수하고, 결과는 n8n 이 Discord REST 로 낸다
  if (it.isButton()) {
    const envelope = baseEnvelope(it);
    envelope.kind = 'component';
    envelope.name = it.customId;
    envelope.can_approve = canApprove(it);
    envelope.interaction = { application_id: it.applicationId, token: it.token };
    try {
      await it.deferUpdate();
    } catch (e) {
      console.error(`[defer] 버튼 실패 ${it.id}: ${e.code ?? e.name}`);
      return;
    }
    await relay('pyeon/order', envelope);
    return;
  }
  if (!it.isChatInputCommand()) return; // 선택 · 입력창 · 자동완성은 D-05 확장
  const envelope = baseEnvelope(it);
  envelope.can_approve = canApprove(it);
  envelope.kind = 'command';
  envelope.name = it.commandName;
  envelope.options = Object.fromEntries(it.options.data.map((o) => [o.name, o.value]));
  envelope.interaction = { application_id: it.applicationId, token: it.token };
  try {
    await it.deferReply();
  } catch (e) {
    console.error(`[defer] 실패 ${it.id}: ${e.code ?? e.name}`);
    return;
  }
  const path = it.commandName === '문의' ? 'pyeon/qna' : 'pyeon/order';
  await relay(path, envelope);
});

// 스레드 일반 메시지 — 봇이 연 스레드에서만 (QnA 후속 질문 F-027 · 계획 스레드 INT-106)
client.on(Events.MessageCreate, async (msg) => {
  if (msg.author.bot || !msg.inGuild() || !msg.channel.isThread()) return;
  if (msg.channel.ownerId !== client.user.id) return;
  const path = webhookForChannel(msg.channel.parentId);
  if (!path) return;
  const envelope = baseEnvelope(msg);
  envelope.kind = 'message';
  envelope.name = 'thread_message';
  envelope.text = msg.content;
  envelope.user = { id: msg.author.id, display_name: msg.member?.displayName ?? msg.author.username };
  envelope.parent_channel_id = msg.channel.parentId;
  try { await msg.channel.sendTyping(); } catch { /* 표시 실패는 무시 */ }
  await relay(path, envelope);
});

client.login(process.env.DISCORD_BOT_TOKEN);
