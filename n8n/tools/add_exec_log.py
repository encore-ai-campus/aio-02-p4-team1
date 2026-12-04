#!/usr/bin/env python3
"""
add_exec_log — 모든 워크플로우 정본(n8n/workflows/src/*.json)에 실행 기록 노드 6개를 넣는다

    python n8n/tools/add_exec_log.py            # 미리보기 (바꿀 파일 · 노드만 출력)
    python n8n/tools/add_exec_log.py --apply    # 정본에 쓴다 (다시 돌려도 결과가 같다 — [LOG] 노드를 지우고 다시 넣는다)

넣는 노드 (DB 표 · 조회 뷰: sql/07_exec_log.sql)

    트리거 → [LOG] 시작 준비 → [LOG] 시작 기록 → [LOG] 입력 복원 → (트리거가 원래 잇던 노드들)
    (원래 출구) → [LOG] 종료 준비 → [LOG] 종료 기록 → [LOG] 출구 복원        ← 새 출구 (G-A4 출구 1개 유지)

    - 시작 기록은 항목마다 돈다(queryBatching independently) — 입력 복원이 $('트리거').item 으로
      항목 짝(pairedItem)을 그대로 이어 받게 하려고. 행은 실행당 1줄만 쓴다(NOT EXISTS)
    - 종료 기록은 한 번만 돈다(executeOnce). 출구 복원이 원래 출구의 출력을 그대로 돌려주므로
      서브워크플로우의 반환값 · 웹훅 lastNode 응답이 바뀌지 않는다
    - 실패는 error_alert(오류 워크플로우)가 따로 쓴다

조건: 워크플로우마다 트리거 1개 · 출구 1개 (n8nctl check G-A4). 아니면 건너뛰고 알린다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "n8n" / "workflows" / "src"
MANIFEST = ROOT / "n8n" / "manifest.json"

P = "[LOG] "
N_SPREP, N_SLOG, N_SRES = P + "시작 준비", P + "시작 기록", P + "입력 복원"
N_EPREP, N_ELOG, N_ERES = P + "종료 준비", P + "종료 기록", P + "출구 복원"
LOG_NAMES = {N_SPREP, N_SLOG, N_SRES, N_EPREP, N_ELOG, N_ERES}

STICKY = "n8n-nodes-base.stickyNote"
REF_KEYS = ["batch_id", "ar_id", "session_id", "request_id", "close_date", "run_id"]


def flow_of(key: str) -> str:
    """exec_log.flow — 기존 값(order · qna · daily · alert · ingest · eval)에 debug 를 더한다"""
    if key == "error_alert":
        return "alert"
    if key.startswith("qna_") or key in ("kb_search", "tool_history"):
        return "qna"
    if key.startswith(("daily_", "periodic_")) or key in ("tool_odoo_waste", "tool_food_social_trend"):  # 마감 · 정기 보고
        return "daily"
    if key.startswith("kb_ingest"):
        return "ingest"
    if key == "kb_hitrate":
        return "eval"
    if key.startswith("smoke_") or key == "debug_router":
        return "debug"
    return "order"


def actor_of(nodes: list[dict]) -> str:
    """양식 6절 actor — 워크플로우가 하는 일의 주체. LLM 노드가 있으면 llm, 외부 호출이 있으면 external, 아니면 rule"""
    types = [n.get("type", "") for n in nodes if n.get("name") not in LOG_NAMES]
    if any("langchain" in t for t in types):
        return "llm"
    if any(t.split(".")[-1] in ("httpRequest", "odoo") for t in types):
        return "external"
    return "rule"


def trigger_kind(t: str) -> str:
    """exec_log.mode — 실행 방식. n8n 2.x 의 $execution.mode 는 production · test 만 주므로 트리거 종류로 정한다"""
    return {"n8n-nodes-base.webhook": "webhook", "n8n-nodes-base.scheduleTrigger": "schedule",
            "n8n-nodes-base.executeWorkflowTrigger": "subworkflow", "n8n-nodes-base.errorTrigger": "error",
            "n8n-nodes-base.manualTrigger": "manual"}.get(t, t.split(".")[-1])


def is_trigger(n: dict) -> bool:
    t = n.get("type", "")
    return t.lower().endswith("trigger") or t == "n8n-nodes-base.webhook"


def strip_log(w: dict) -> None:
    """이미 들어간 [LOG] 노드를 빼고 원래 연결로 되돌린다"""
    conns = w["connections"]
    names = {n["name"] for n in w["nodes"]}
    if N_SRES in names:
        trig = next(s for s, c in conns.items() if any(x["node"] == N_SPREP for o in c.get("main", []) for x in (o or [])))
        conns[trig]["main"] = conns.get(N_SRES, {}).get("main", [[]])
    for s, c in list(conns.items()):
        for o in c.get("main", []):
            if o:
                o[:] = [x for x in o if x["node"] != N_EPREP]
        # 출구 노드는 원래 연결 키가 없었다 — 빈 키를 남기면 다시 넣을 때 키 순서가 달라진다
        if set(c) == {"main"} and not any(o for o in c["main"]):
            del conns[s]
    w["nodes"] = [n for n in w["nodes"] if n["name"] not in LOG_NAMES]
    for k in LOG_NAMES:
        conns.pop(k, None)


def topology(w: dict) -> tuple[list[str], list[str]]:
    conns = w["connections"]
    sub = {s for s, c in conns.items() for t in c if t != "main"}
    live = [n for n in w["nodes"] if n["type"] != STICKY and not n.get("disabled") and n["name"] not in sub]
    trig = [n["name"] for n in live if is_trigger(n)]
    term = [n["name"] for n in live if not any(o for o in ((conns.get(n["name"]) or {}).get("main") or []))]
    return trig, term


def js(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def make_nodes(key: str, flow: str, actor: str, kind: str, trig: str, exit_: str, tpos: list, xpos: list) -> list[dict]:
    head = "// [LOG] 실행 기록 — n8n/tools/add_exec_log.py 가 넣는다. 손으로 고치지 말고 스크립트를 고친다 (sql/07_exec_log.sql)\n"
    sprep = head + f"""// 시작 준비: 업무 식별자만 뽑는다. 원문 메시지 · 키는 남기지 않는다(산출물 양식 6절)
const j = $json || {{}};
const b = (j.body && typeof j.body === 'object') ? j.body : {{}};
let ref_kind = '', ref_id = '';
for (const k of {json.dumps(REF_KEYS)}) {{
  const v = j[k] ?? b[k];
  if (v !== undefined && v !== null && v !== '' && typeof v !== 'object') {{ ref_kind = k; ref_id = String(v).slice(0, 80); break; }}
}}
return {{ json: {{ flow: {js(flow)}, workflow_key: {js(key)}, workflow_name: String($workflow.name || ''),
  execution_id: String($execution.id), mode: {js(kind)} + ($execution.mode === 'test' ? ':test' : ''), ref_kind, ref_id,
  items: $({js(trig)}).all().length }} }};"""
    sres = head + f"""// 입력 복원: 시작 기록(Postgres)의 출력 대신 트리거 항목을 그대로 다음 노드에 넘긴다 (항목 짝 유지)
const it = $({js(trig)}).item;
return it.binary ? {{ json: it.json, binary: it.binary }} : {{ json: it.json }};"""
    eprep = head + f"""// 종료 준비: 출구 출력에서 결과 코드 · 상태 · 오류 코드만 뽑는다
const out = $input.all();
const j = (out[0] && out[0].json) || {{}};
const pick = (v, n) => (v === undefined || v === null || typeof v === 'object') ? '' : String(v).slice(0, n);
const SECRET_RE = new RegExp(['s' + 'k-[A-Za-z0-9_-]{{8,}}', 'ey' + 'JhbGci[A-Za-z0-9_.-]*', 'gh[pousr]_[A-Za-z0-9]{{10,}}', 'post' + 'gres(?:ql)?:[^ ]+', 'Bearer +[A-Za-z0-9._-]+', 'Bot +[A-Za-z0-9._-]{{20,}}'].join('|'), 'g');
const eo = j.error ?? (j.body && typeof j.body === 'object' ? j.body.error : undefined);   // 웹훅 응답은 body.error
const e = (eo && typeof eo === 'object') ? (eo.code || eo.message) : eo;
const result = pick(j.result ?? j.outcome ?? j.verdict ?? j.code ?? (j.ok === true ? 'ok' : j.ok === false ? 'not_ok' : ''), 60);
return [{{ json: {{ flow: {js(flow)}, workflow_key: {js(key)}, actor: {js(actor)}, execution_id: String($execution.id),
  result, status_to: pick(j.status, 40), error_code: pick(e, 200).replace(SECRET_RE, '[가림]').slice(0, 120), items: out.length }} }}];"""
    eres = head + f"""// 출구 복원: 원래 출구의 출력을 그대로 돌려준다 (서브워크플로우 반환값 · 웹훅 응답 유지)
return $({js(exit_)}).all().map(it => it.binary ? {{ json: it.json, binary: it.binary }} : {{ json: it.json }});"""

    slog_q = ("WITH ins AS (\n"
              "  INSERT INTO exec_log (flow, step, status, n8n_execution_id, workflow_key, workflow_name, mode, actor, ref_kind, ref_id, items)\n"
              "  SELECT $1::text, '시작', 'start', $2::text, $3::text, $4::text, NULLIF($5::text, ''), 'system', NULLIF($6::text, ''), NULLIF($7::text, ''), $8::int\n"
              "  WHERE NOT EXISTS (SELECT 1 FROM exec_log WHERE n8n_execution_id = $2::text AND step = '시작')\n"
              "  RETURNING id)\n"
              "SELECT count(*)::int AS logged FROM ins;")
    elog_q = ("INSERT INTO exec_log (flow, step, status, n8n_execution_id, workflow_key, workflow_name, mode, actor, ref_kind, ref_id, result, status_to, error_code, items, duration_ms)\n"
              "SELECT $1::text, '종료', 'ok', $2::text, $3::text, s.workflow_name, s.mode, $4::text, s.ref_kind, s.ref_id,\n"
              "       NULLIF($5::text, ''), NULLIF($6::text, ''), NULLIF($7::text, ''), $8::int,\n"
              "       CASE WHEN s.created_at IS NULL THEN NULL ELSE (extract(epoch FROM clock_timestamp() - s.created_at) * 1000)::int END\n"
              "FROM (SELECT 1) one\n"
              "LEFT JOIN LATERAL (SELECT * FROM exec_log WHERE n8n_execution_id = $2::text AND step = '시작' ORDER BY id LIMIT 1) s ON true\n"
              "RETURNING id;")
    cred = {"postgres": "@@CRED:db@@"}
    tx, ty = tpos
    xx, xy = xpos
    return [
        {"parameters": {"mode": "runOnceForEachItem", "jsCode": sprep}, "id": f"log-{key}-sprep", "name": N_SPREP,
         "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [tx, ty + 260]},
        {"parameters": {"operation": "executeQuery", "query": slog_q,
                        "options": {"queryBatching": "independently",
                                    "queryReplacement": "={{ [ $json.flow, $json.execution_id, $json.workflow_key, $json.workflow_name, $json.mode, $json.ref_kind, $json.ref_id, $json.items ] }}"}},
         "id": f"log-{key}-slog", "name": N_SLOG, "type": "n8n-nodes-base.postgres", "typeVersion": 2.6,
         "position": [tx + 220, ty + 260], "credentials": cred, "onError": "continueRegularOutput", "alwaysOutputData": True,
         "notes": "실행 기록 — 기록 실패(DB 장애)는 흐름을 멈추지 않는다 · 시작 한 줄(sql/07_exec_log.sql). 항목마다 돌지만 행은 실행당 1줄"},
        {"parameters": {"mode": "runOnceForEachItem", "jsCode": sres}, "id": f"log-{key}-sres", "name": N_SRES,
         "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [tx + 440, ty + 260]},
        {"parameters": {"jsCode": eprep}, "id": f"log-{key}-eprep", "name": N_EPREP,
         "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [xx, xy + 260]},
        {"parameters": {"operation": "executeQuery", "query": elog_q,
                        "options": {"queryReplacement": "={{ [ $json.flow, $json.execution_id, $json.workflow_key, $json.actor, $json.result, $json.status_to, $json.error_code, $json.items ] }}"}},
         "id": f"log-{key}-elog", "name": N_ELOG, "type": "n8n-nodes-base.postgres", "typeVersion": 2.6,
         "position": [xx + 220, xy + 260], "credentials": cred, "executeOnce": True, "onError": "continueRegularOutput", "alwaysOutputData": True,
         "notes": "실행 기록 — 기록 실패는 흐름을 멈추지 않는다 · 종료 한 줄 · 처리시간(시작 기록부터 ms)"},
        {"parameters": {"jsCode": eres}, "id": f"log-{key}-eres", "name": N_ERES,
         "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [xx + 440, xy + 260]},
    ]


def link(a: str, b: str) -> dict:
    return {"main": [[{"node": b, "type": "main", "index": 0}]]}


def inject(w: dict, key: str, flow: str) -> str:
    strip_log(w)
    trig, term = topology(w)
    if len(trig) != 1 or len(term) != 1:
        return f"건너뜀 — 트리거 {trig} · 출구 {term} (각 1개여야 한다)"
    t, x = trig[0], term[0]
    by = {n["name"]: n for n in w["nodes"]}
    actor = actor_of(w["nodes"])
    w["nodes"] += make_nodes(key, flow, actor, trigger_kind(by[t]["type"]), t, x, by[t]["position"], by[x]["position"])
    conns = w["connections"]
    orig = (conns.get(t) or {}).get("main") or [[]]
    conns[t] = link(t, N_SPREP)
    conns[N_SPREP] = link(N_SPREP, N_SLOG)
    conns[N_SLOG] = link(N_SLOG, N_SRES)
    conns[N_SRES] = {"main": orig}
    conns.setdefault(x, {})["main"] = [[{"node": N_EPREP, "type": "main", "index": 0}]]
    conns[N_EPREP] = link(N_EPREP, N_ELOG)
    conns[N_ELOG] = link(N_ELOG, N_ERES)
    return f"트리거 [{t}] · 출구 [{x}] · flow {flow} · actor {actor} · mode {trigger_kind(by[t]['type'])}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    keys = {Path(w["file"]).stem: w["key"] for w in json.loads(MANIFEST.read_text(encoding="utf-8"))["workflows"]}
    skipped = 0
    for f in sorted(SRC.glob("*.json")):
        with open(f, encoding="utf-8", newline="") as fh:
            raw = fh.read()
        crlf = "\r\n" in raw
        w = json.loads(raw)
        key = keys.get(f.stem, f.stem)
        msg = inject(w, key, flow_of(key))
        if msg.startswith("건너뜀"):
            skipped += 1
        print(f"{f.name:28s} {msg}")
        if a.apply and not msg.startswith("건너뜀"):
            out = json.dumps(w, ensure_ascii=False, indent=2) + "\n"
            if crlf:
                out = out.replace("\n", "\r\n")   # 작업 트리의 줄바꿈을 그대로 둔다 (core.autocrlf)
            if out != raw:
                with open(f, "w", encoding="utf-8", newline="") as fh:
                    fh.write(out)
    print(("적용" if a.apply else "미리보기 — --apply 로 쓴다") + f" · 건너뜀 {skipped}")
    sys.exit(1 if skipped else 0)


if __name__ == "__main__":
    main()
