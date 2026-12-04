// 편AI점 Discord 봇 — 중계만 한다.
//
//   Discord 이벤트 -> 상호작용 봉투 v1 (D-02 1절) -> n8n 진입 웹훅 (Header Auth X-Pyeon-Bot-Token)
//
// 이 봇이 하지 않는 것 (D-02 1절): 채널 판정 · 권한 판정 · 입력 해석 · 응답 문구 작성.
// 봇이 하는 응답은 3초 안의 지연 응답(type 5 · 6)과, n8n 이 받지 못했거나 늦을 때의 고정 안내 2종(F-046 · F-047)뿐이다. 결과 메시지는 n8n 이 Discord REST 로 보낸다.
//
// 어느 웹훅으로 보낼지는 "명령 이름 / 스레드의 부모 채널"로만 정한다 — 처리 흐름 판단이 아니라 주소 선택이다.
//   /문의 · QnA 채널 스레드의 일반 메시지 · 원문 보기 버튼(src:) -> /webhook/pyeon/qna    (API-002)
//   /발주점검 · /근거 · /정책 · 버튼 · 선택 메뉴 · 입력창 · 계획 스레드 -> /webhook/pyeon/order (API-003, 증분 3)
//   자동완성(/근거 상품)                    -> /webhook/pyeon/order/autocomplete (API-004, 동기 — 결과를 그대로 respond)
//   수량 수정 · 재제안 입력창 열기(act:catqty · sel:catqty · act:replan) -> /webhook/pyeon/order/modal (API-005, 동기 — 입력창은 첫 응답으로만 열린다)
//
// 환경변수: DISCORD_BOT_TOKEN · N8N_INTERNAL_URL(기본 http://n8n:5678) · BOT_WEBHOOK_TOKEN
//           QNA_CHANNEL_ID · ORDER_CHANNEL_ID (스레드 메시지를 어느 웹훅으로 보낼지 — 비면 QnA 로 본다)
import { Client, Events, GatewayIntentBits, MessageFlags, Partials, PermissionFlagsBits } from 'discord.js';

const env = (k, d) => process.env[k] || d;
const N8N = env('N8N_INTERNAL_URL', 'http://n8n:5678').replace(/\/$/, '');
const BOT_TOKEN_HEADER = 'X-Pyeon-Bot-Token';
const QNA_CHANNEL_ID = env('QNA_CHANNEL_ID', '');
const ORDER_CHANNEL_ID = env('ORDER_CHANNEL_ID', '');
const TIMEOUT_MS = 10_000;
// F-046 예외 — 명령 지연 응답 뒤 이 시간이 지나도 n8n 이 응답 자리를 고치지 않았으면(아직 '생각 중') 요청자에게만 늦어짐 안내
const LATE_MS = 30_000;
const LATE_TEXT = '처리가 늦어지고 있습니다. 결과는 준비되는 대로 올립니다.';
// F-047 — n8n 으로 전달하지 못했을 때(연결 실패 · 시간 초과 · 4xx · 5xx). 문구는 봇이 정하는 유일한 안내다(n8n 이 받지 못했으므로)
const RELAY_FAIL_TEXT = '요청을 전달하지 못했습니다. 잠시 후 다시 시도해 주세요.';
const relayOk = (st) => st === 409 || (st >= 200 && st < 300);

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
// F-045 승인자 — APPROVER_ROLE_IDS(쉼표, Discord 역할 ID)가 있으면 그 역할을 가진 사람만. 비어 있으면 발주 채널을 볼 수 있는 사람(이전 동작)
const APPROVER_ROLES = (process.env.APPROVER_ROLE_IDS || '').split(',').map(s => s.trim()).filter(Boolean);
function canApprove(it) {
  try {
    if (APPROVER_ROLES.length) { const r = it.member && it.member.roles; const ids = r && r.cache ? [...r.cache.keys()] : Array.isArray(r) ? r : []; return APPROVER_ROLES.some(x => ids.includes(x)); }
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

// 자동완성 — Discord 가 3초 안 응답을 요구한다. n8n 이 2.5초 안에 못 주면 빈 목록(D-02 API-004). 후보는 n8n 이 만든 것을 그대로 전달
const AC_TIMEOUT_MS = 2_500;
async function relayAutocomplete(envelope) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), AC_TIMEOUT_MS);
  try {
    const res = await fetch(`${N8N}/webhook/pyeon/order/autocomplete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', [BOT_TOKEN_HEADER]: process.env.BOT_WEBHOOK_TOKEN },
      body: JSON.stringify(envelope),
      signal: ctl.signal,
    });
    if (!res.ok) return [];
    const j = await res.json();
    return Array.isArray(j.choices) ? j.choices.slice(0, 25) : [];
  } catch (e) {
    console.error(`[autocomplete] 실패 request_id=${envelope.request_id}: ${e.name}`);
    return [];
  } finally {
    clearTimeout(t);
  }
}

// 입력창 정의 — Discord 는 입력창을 첫 응답(3초 안)으로만 연다. n8n 이 2.5초 안에 못 주면 다시 눌러 달라고 안내(D-02 API-005). 열지 말지 · 문구는 n8n 이 정한다
async function relayModal(envelope) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), AC_TIMEOUT_MS);
  try {
    const res = await fetch(`${N8N}/webhook/pyeon/order/modal`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', [BOT_TOKEN_HEADER]: process.env.BOT_WEBHOOK_TOKEN },
      body: JSON.stringify(envelope),
      signal: ctl.signal,
    });
    return res.ok ? await res.json() : null;
  } catch (e) {
    console.error(`[modal] 실패 request_id=${envelope.request_id}: ${e.name}`);
    return null;
  } finally {
    clearTimeout(t);
  }
}

// 전달 실패 안내 — 명령은 응답 자리를 고친다(아직 '생각 중'이므로), 버튼 · 입력창은 요청자 전용 후속 메시지
async function notifyRelayFail(it, how) {
  try {
    if (how === 'edit') await it.editReply({ content: RELAY_FAIL_TEXT, allowedMentions: { parse: [] } });
    else await it.followUp({ content: RELAY_FAIL_TEXT, flags: MessageFlags.Ephemeral });
  } catch (e) { console.error(`[relay-fail] 안내 실패 ${it.id}: ${e.code ?? e.name}`); }
}

// 늦어짐 안내 — LATE_MS 뒤 응답 자리가 아직 Loading(생각 중)이면 요청자에게만 한 번. n8n 이 이미 고쳤으면 아무것도 하지 않는다
function watchLate(it) {
  setTimeout(async () => {
    try {
      const m = await it.fetchReply();
      if (m.flags?.has(MessageFlags.Loading)) await it.followUp({ content: LATE_TEXT, flags: MessageFlags.Ephemeral });
    } catch (e) { console.error(`[late] 확인 실패 ${it.id}: ${e.code ?? e.name}`); }
  }, LATE_MS).unref?.();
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
  // 버튼 · 선택 메뉴 — custom_id 를 그대로 name 에, 고른 값은 values 에 넣는다(D-02 2절). 3초 안에 type 6(지연 갱신)으로 접수하고, 결과는 n8n 이 Discord REST 로 낸다
  if (it.isButton() || it.isStringSelectMenu()) {
    const envelope = baseEnvelope(it);
    envelope.kind = 'component';
    envelope.name = it.customId;
    envelope.values = it.isStringSelectMenu() ? it.values.map(String) : [];
    envelope.can_approve = canApprove(it);
    envelope.interaction = { application_id: it.applicationId, token: it.token };
    // 입력창을 여는 버튼 — 수량 수정(act|sel:catqty) · 재제안 조건(act:replan, F-053). 입력창은 첫 응답으로만 열린다
    if (/^((act|sel):catqty:|act:replan:)/.test(it.customId)) {
      const r = await relayModal(envelope);
      try {
        if (r && r.type === 'modal' && r.modal) await it.showModal(r.modal);
        else await it.reply({ content: (r && r.content) || '입력창을 여는 중입니다 — 다시 눌러 주세요.', flags: MessageFlags.Ephemeral });
      } catch (e) { console.error(`[modal] 열기 실패 ${it.id}: ${e.code ?? e.name}`); }
      return;
    }
    try {
      await it.deferUpdate();
    } catch (e) {
      console.error(`[defer] 버튼 실패 ${it.id}: ${e.code ?? e.name}`);
      return;
    }
    // 원문 보기(src:<chunk_id> · src:menu, SCR-205)는 QnA 답변에 붙은 것이라 문의 웹훅으로. 나머지 버튼 · 메뉴는 발주
    const st = await relay(/^src:/.test(it.customId) ? 'pyeon/qna' : 'pyeon/order', envelope);
    if (!relayOk(st)) await notifyRelayFail(it, 'followUp');
    return;
  }
  // 입력창 제출(수량 수정 qty:<AR>:<category> · 재제안 조건 rp:<AR>, F-053) — 입력값은 fields.qty. 메시지에서 연 입력창이면 지연 갱신, 아니면 요청자 전용 지연 응답
  if (it.isModalSubmit()) {
    const envelope = baseEnvelope(it);
    envelope.kind = 'modal';
    envelope.name = it.customId;
    let qty = '';
    try { qty = it.fields.getTextInputValue('qty') ?? ''; } catch { qty = ''; }
    envelope.fields = { qty };
    envelope.can_approve = canApprove(it);
    envelope.interaction = { application_id: it.applicationId, token: it.token };
    try {
      if (it.isFromMessage()) await it.deferUpdate(); else await it.deferReply({ flags: MessageFlags.Ephemeral });
    } catch (e) {
      console.error(`[defer] 입력창 실패 ${it.id}: ${e.code ?? e.name}`);
      return;
    }
    const st = await relay('pyeon/order', envelope);
    if (!relayOk(st)) await notifyRelayFail(it, 'followUp');
    return;
  }
  if (it.isAutocomplete()) {
    const f = it.options.getFocused(true);
    const envelope = baseEnvelope(it);
    envelope.kind = 'autocomplete';
    envelope.name = it.commandName;
    envelope.sub = it.options.getSubcommand(false) ?? '';   // /정책 조회 · 변경 · 상품 · 날씨 — 변경이면 바꿀 수 있는 항목만 후보로
    envelope.options = { [f.name]: { value: String(f.value ?? ''), focused: true } };
    const choices = await relayAutocomplete(envelope);
    try { await it.respond(choices); } catch (e) { console.error(`[autocomplete] respond 실패 ${it.id}: ${e.code ?? e.name}`); }
    return;
  }
  if (!it.isChatInputCommand()) return;
  const envelope = baseEnvelope(it);
  envelope.can_approve = canApprove(it);
  envelope.kind = 'command';
  envelope.name = it.commandName;
  // 하위 명령(/정책 조회 · 변경)은 _sub 에 이름을 싣고 그 옵션을 펼친다
  const flat = (arr) => (arr || []).flatMap((o) => (o.type === 1 ? [['_sub', o.name], ...flat(o.options)] : [[o.name, o.value]]));
  envelope.options = Object.fromEntries(flat(it.options.data));
  envelope.interaction = { application_id: it.applicationId, token: it.token };
  // /근거 · /정책 은 요청자 전용(SCR-114 · SCR-110) — 지연 응답부터 ephemeral 이어야 n8n 이 @original 을 고쳐도 나에게만 보인다
  const privateReply = ['근거', '정책'].includes(it.commandName);
  try {
    await it.deferReply(privateReply ? { flags: MessageFlags.Ephemeral } : {});
  } catch (e) {
    console.error(`[defer] 실패 ${it.id}: ${e.code ?? e.name}`);
    return;
  }
  const path = it.commandName === '문의' ? 'pyeon/qna' : 'pyeon/order';
  const st = await relay(path, envelope);
  if (!relayOk(st)) { await notifyRelayFail(it, 'edit'); return; }
  watchLate(it);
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
  const st = await relay(path, envelope);
  if (!relayOk(st)) { try { await msg.reply({ content: RELAY_FAIL_TEXT, allowedMentions: { parse: [] } }); } catch { /* 실행 기록(로그)만 */ } }
});

client.login(process.env.DISCORD_BOT_TOKEN);
