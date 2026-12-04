#!/usr/bin/env python3
"""
n8nctl — LLM-Agent-Framework n8n 트랙의 점검 · 빌드 · 배포 도구 (표준 라이브러리만 사용)

프로젝트 루트에서 실행한다.

    python n8n/tools/n8nctl.py check  [--env dev] [--json] [--design]  # 규약 · G-A3 · G-A4 · 상한 (+ 설계 ID 대조)
    python n8n/tools/n8nctl.py order  [--env dev]            # 의존 순서 (서브워크플로우 먼저)
    python n8n/tools/n8nctl.py build  [--env dev]            # n8n/dist/<env>/*.json  (n8n UI import 용)
    python n8n/tools/n8nctl.py deploy [--env dev] [--dry-run]# n8n REST API 로 생성/갱신 + ID 치환
    python n8n/tools/n8nctl.py pull   [--env dev]            # 인스턴스 → n8n/pull/<env>/ (src 를 덮어쓰지 않는다)
    python n8n/tools/n8nctl.py lock   [--env dev] key=ID ... # 수동 import 후 워크플로우 ID 기록
    python n8n/tools/n8nctl.py handoff [--env prod]          # 실행 인벤토리 n8n/dist/<env>/handoff.md (05.리포트 실행가이드의 근거)
    python n8n/tools/n8nctl.py call <key> [--json '{..}'] [--files data/raw/*.md]
                                                             # 웹훅 워크플로우(측정 · 평가 · debug · 적재) 실행 -> n8n/runs/<env>/

원본(src)에는 인스턴스마다 달라지는 값을 직접 쓰지 않는다. 아래 마커로 쓴다.

    @@PROMPT:<name>@@   prompts/<name>.md 의 내용          (D-11 · D-14 — 프롬프트 정본은 prompts/)
    @@VAR:<NAME>@@      n8n/env/<env>.json 의 vars 값        (모델명 · 상한 등. 문자열 전체가 마커면 타입 유지)
    @@WF:<key>@@        배포된 워크플로우 ID (n8n/env/<env>.lock.json)
    @@CRED:<key>@@      n8n/env/<env>.json 의 credentials -> {"id","name"}
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path.cwd()
N8N = ROOT / "n8n"
PROMPTS = ROOT / "prompts"
DOCS = ROOT / "03.구현문서"

MARK = re.compile(r"@@(PROMPT|VAR|WF|CRED):([A-Za-z0-9_.\-]+)@@")
DESIGN_ID_IN_NAME = re.compile(r"^\[([A-Z]+-\d+)\]")
DESIGN_ID_IN_NOTES = re.compile(r"^\s*((?:TOOL|N)-\d+)")
SECRET = re.compile(r"sk-[A-Za-z0-9_\-]{16,}|sk-ant-|eyJhbGci|gh[pousr]_[A-Za-z0-9]{20,}|postgres(?:ql)?://[^\s:@]+:[^\s@]+@")

# 공개 API 가 받는 settings 키 (그 밖의 키는 400 을 낸다)
SETTINGS_ALLOWED = {
    "saveExecutionProgress", "saveManualExecutions", "saveDataErrorExecution",
    "saveDataSuccessExecution", "executionTimeout", "errorWorkflow", "timezone",
    "executionOrder", "callerPolicy", "callerIds",
}

AGENT_TYPES = {"@n8n/n8n-nodes-langchain.agent"}
PROMPT_BEARING = {
    "@n8n/n8n-nodes-langchain.agent",
    "@n8n/n8n-nodes-langchain.chainLlm",
    "@n8n/n8n-nodes-langchain.informationExtractor",
    "@n8n/n8n-nodes-langchain.textClassifier",
    "@n8n/n8n-nodes-langchain.sentimentAnalysis",
}
SUBWF_CALLERS = {"n8n-nodes-base.executeWorkflow", "@n8n/n8n-nodes-langchain.toolWorkflow"}
POSTGRES_TYPES = {"n8n-nodes-base.postgres", "n8n-nodes-base.postgresTool"}
STICKY = "n8n-nodes-base.stickyNote"


# --------------------------------------------------------------------------- 공통

def die(msg: str, code: int = 2):
    print(f"[중단] {msg}", file=sys.stderr)
    sys.exit(code)


def load_json(p: Path, default=None):
    if not p.exists():
        if default is not None:
            return copy.deepcopy(default)
        die(f"파일이 없다: {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        die(f"JSON 파싱 실패: {p} — {e}")


def save_json(p: Path, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def manifest():
    m = load_json(N8N / "manifest.json")
    keys = [w["key"] for w in m.get("workflows", [])]
    dup = {k for k in keys if keys.count(k) > 1}
    if dup:
        die(f"manifest.json 에 key 중복: {sorted(dup)}")
    return m


def env_conf(env: str):
    return load_json(N8N / "env" / f"{env}.json")


def missing_required_vars(conf) -> list:
    """env 파일의 require_vars 중 값이 비어 있는 것. 비면 '가리지 않는다'로 동작하는 vars(채널 ID 등)를 prod 에서 막는다"""
    v = conf.get("vars", {})
    return [k for k in conf.get("require_vars", []) if not str(v.get(k) or "").strip()]


def lock_path(env: str) -> Path:
    return N8N / "env" / f"{env}.lock.json"


def load_lock(env: str):
    return load_json(lock_path(env), default={"workflows": {}})


def workflows_for_env(m, env):
    return [w for w in m["workflows"] if env in w.get("envs", ["dev", "prod"])]


def load_src(w):
    if not w.get("file"):
        die(f"manifest 항목 {w.get('key', '?')} 에 file 이 없다 — 형식: "
            '{"key":"chat_main","name":"채팅 진입","file":"workflows/src/chat_main.json","role":"main","envs":["dev","prod"],"activate":true}'
            " (file 은 n8n/ 기준 상대경로)")
    return load_json(N8N / w["file"])


def walk_strings(obj, path=""):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk_strings(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_strings(v, f"{path}[{i}]")


def markers_in(obj, kind=None):
    out = set()
    for _, s in walk_strings(obj):
        for m in MARK.finditer(s):
            if kind is None or m.group(1) == kind:
                out.add((m.group(1), m.group(2)))
    return out


def deps_of(src) -> set[str]:
    return {k for _, k in markers_in(src, "WF")}


def topo_order(m, env):
    wfs = workflows_for_env(m, env)
    keys = [w["key"] for w in wfs]
    deps = {w["key"]: deps_of(load_src(w)) for w in wfs}
    for k, ds in deps.items():
        missing = ds - set(keys)
        if missing:
            die(f"{k} 가 manifest({env})에 없는 워크플로우를 부른다: {sorted(missing)}")
    order, done = [], set()
    while len(order) < len(keys):
        progressed = False
        for k in keys:
            if k not in done and deps[k] <= done:
                order.append(k)
                done.add(k)
                progressed = True
        if not progressed:
            die(f"서브워크플로우 호출에 순환이 있다: {sorted(set(keys) - done)}")
    return order, deps


def read_prompt(name: str) -> str | None:
    p = PROMPTS / f"{name}.md"
    if not p.exists():
        return None
    text = p.read_text(encoding="utf-8")
    # 머리 HTML 주석(메타데이터)은 런타임 프롬프트가 아니다
    text = re.sub(r"\A\s*<!--.*?-->\s*", "", text, flags=re.S)
    return text.rstrip("\n")


# --------------------------------------------------------------------------- 렌더링

class Renderer:
    def __init__(self, env: str, conf, lock, strict_wf: bool):
        self.env, self.conf, self.lock, self.strict_wf = env, conf, lock, strict_wf
        self.unresolved: set[tuple[str, str]] = set()
        self.warnings: list[str] = []

    def resolve(self, kind, key):
        if kind == "PROMPT":
            return read_prompt(key)
        if kind == "VAR":
            return self.conf.get("vars", {}).get(key)
        if kind == "WF":
            return self.lock.get("workflows", {}).get(key) or None  # 빈 문자열은 미해결이다
        if kind == "CRED":
            c = self.conf.get("credentials", {}).get(key)
            if c is None:
                return None
            if not c.get("id"):
                self.warnings.append(f"credentials.{key}.id 가 비어 있다 — import 후 n8n 화면에서 직접 선택해야 한다")
            return {"id": c.get("id", ""), "name": c.get("name", key)}
        return None

    def render(self, obj):
        if isinstance(obj, str):
            full = MARK.fullmatch(obj) or (obj.startswith("=") and MARK.fullmatch(obj[1:]))
            if full:
                kind, key = full.group(1), full.group(2)
                val = self.resolve(kind, key)
                if val is None:
                    self.unresolved.add((kind, key))
                    return obj
                if obj.startswith("=") and isinstance(val, str):
                    return "=" + val
                return val

            def sub(m):
                val = self.resolve(m.group(1), m.group(2))
                if val is None or isinstance(val, dict):
                    self.unresolved.add((m.group(1), m.group(2)))
                    return m.group(0)
                return str(val)

            return MARK.sub(sub, obj)
        if isinstance(obj, dict):
            return {k: self.render(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.render(v) for v in obj]
        return obj


def normalize(src, name: str):
    """import / API 에 넘길 형태로 정리한다. 인스턴스 고유값과 실데이터(pinData)를 걷어낸다."""
    nodes = copy.deepcopy(src.get("nodes", []))
    for n in nodes:
        wid = n.get("parameters", {}).get("workflowId")
        if isinstance(wid, dict) and wid.get("__rl"):
            for k in ("cachedResultName", "cachedResultUrl"):
                wid.pop(k, None)
            wid["mode"] = "id"
        # webhookId 는 남긴다 — 웹훅 · 채팅 URL 이 이 값으로 정해진다 (재배포해도 URL 이 바뀌지 않게)
    settings = {k: v for k, v in (src.get("settings") or {}).items() if k in SETTINGS_ALLOWED}
    settings.setdefault("executionOrder", "v1")
    return {"name": name, "nodes": nodes, "connections": src.get("connections", {}), "settings": settings}


def display_name(m, w):
    return f'{m.get("name_prefix", "")}{w.get("name", w["key"])}'


# --------------------------------------------------------------------------- check

class Report:
    def __init__(self):
        self.rows = []  # (level, workflow, rule, message)

    def add(self, level, wf, rule, msg):
        self.rows.append((level, wf, rule, msg))

    @property
    def fails(self):
        return [r for r in self.rows if r[0] == "FAIL"]


def graph_info(src):
    nodes = {n["name"]: n for n in src.get("nodes", [])}
    conns = src.get("connections", {})
    subnodes = {s for s, c in conns.items() if any(t.startswith("ai_") for t in c)}
    return nodes, conns, subnodes


def is_trigger(n):
    t = n.get("type", "")
    return t.lower().endswith("trigger") or t == "n8n-nodes-base.webhook"


def check_workflow(w, src, m, conf, rep: Report):
    key, role = w["key"], w.get("role", "")
    nodes, conns, subnodes = graph_info(src)
    session_fields = set(m.get("session_fields", []))

    # 연결 무결성
    for s, c in conns.items():
        if s not in nodes:
            rep.add("FAIL", key, "connections", f"없는 노드에서 나가는 연결: {s}")
        for _, outs in c.items():
            for out in outs or []:
                for t in out or []:
                    if t.get("node") not in nodes:
                        rep.add("FAIL", key, "connections", f"{s} -> 없는 노드 {t.get('node')}")

    if src.get("pinData"):
        rep.add("WARN", key, "pinData", "pinData 가 남아 있다 — 실데이터가 저장소에 들어갈 수 있다 (build 는 제거한다)")

    for name, n in nodes.items():
        t = n.get("type", "")
        p = n.get("parameters", {})

        # 비밀값
        for path, s in walk_strings(p):
            if SECRET.search(s):
                rep.add("FAIL", key, "secret", f"[{name}] {path} 에 비밀값으로 보이는 문자열")

        # credential 은 마커로
        for ctype, cval in (n.get("credentials") or {}).items():
            if not (isinstance(cval, str) and MARK.fullmatch(cval)):
                rep.add("FAIL", key, "credential", f"[{name}] {ctype} 가 인스턴스 ID 로 박혀 있다 — \"@@CRED:<key>@@\" 로 바꾼다")

        # 서브워크플로우 참조는 마커로
        if t in SUBWF_CALLERS:
            wid = p.get("workflowId")
            val = wid.get("value") if isinstance(wid, dict) else wid
            if not (isinstance(val, str) and MARK.fullmatch(val) and val.startswith("@@WF:")):
                rep.add("FAIL", key, "subworkflow-ref", f"[{name}] workflowId 가 인스턴스 ID({val}) — \"@@WF:<key>@@\" 로 바꾼다")

        # 프롬프트 정본은 prompts/
        if t in AGENT_TYPES:
            opts = p.get("options") or {}
            sm = opts.get("systemMessage", "")
            if "@@PROMPT:" not in str(sm):
                rep.add("FAIL", key, "D-14 prompt", f"[{name}] systemMessage 가 prompts/ 마커가 아니다 — \"@@PROMPT:<name>@@\"")
            mi = opts.get("maxIterations")
            if not (isinstance(mi, str) and "@@VAR:" in mi):
                rep.add("FAIL", key, "상한(순회)", f"[{name}] options.maxIterations 가 \"@@VAR:...@@\" 로 지정되지 않았다 (현재 {mi!r})")
        elif t in PROMPT_BEARING:
            for path, s in walk_strings(p):
                if re.search(r"(?:^|\.)(inputSchema|jsonSchemaExample|schema)\b", path):
                    continue  # 출력 스키마는 프롬프트가 아니다
                if len(s) > 200 and "@@PROMPT:" not in s:
                    rep.add("WARN", key, "D-14 prompt", f"[{name}] {path} 에 긴 프롬프트가 직접 들어 있다 — prompts/ 로 옮길 것")

        # 모델명은 VAR 로 (provider 전환 단일 지점)
        if t.startswith("@n8n/n8n-nodes-langchain.lmChat") or t.startswith("@n8n/n8n-nodes-langchain.embeddings"):
            model = p.get("model")
            mv = model.get("value") if isinstance(model, dict) else model
            if mv is not None and not (isinstance(mv, str) and "@@VAR:" in mv):
                rep.add("WARN", key, "provider", f"[{name}] 모델이 하드코딩됨({mv}) — \"@@VAR:LLM_MODEL@@\" 등으로")
        # OpenAI Chat Model v1.3+ 는 기본이 Responses API(/v1/responses). OpenAI 호환 게이트웨이 · Ollama 는 대개 미지원 (n8n 2.43 실측)
        if t == "@n8n/n8n-nodes-langchain.lmChatOpenAi" and float(n.get("typeVersion", 0)) >= 1.3:
            rv = p.get("responsesApiEnabled")
            if not (isinstance(rv, str) and "@@VAR:" in rv):
                rep.add("FAIL", key, "provider", f"[{name}] responsesApiEnabled 가 \"@@VAR:LLM_RESPONSES_API@@\" 로 명시되지 않았다 "
                                                 f"(현재 {rv!r}, 생략 시 true) — 호환 API 로 바꾸면 /v1/responses 404 로 멈춘다")

        # G-A3 규칙 1 — 식별자를 LLM 인자로 받지 않는다
        for path, s in walk_strings(p):
            for fm in re.finditer(r"\$fromAI\(\s*['\"]([^'\"]+)['\"]", s):
                if fm.group(1) in session_fields:
                    rep.add("FAIL", key, "G-A3", f"[{name}] 세션 필드 '{fm.group(1)}' 를 $fromAI 로 받는다 — 세션에서 주입해야 한다")
        if t == "@n8n/n8n-nodes-langchain.toolWorkflow":
            vals = ((p.get("workflowInputs") or {}).get("value") or {})
            for f in session_fields:
                v = vals.get(f)
                if v is not None and "$fromAI" in str(v):
                    rep.add("FAIL", key, "G-A3", f"[{name}] 입력 '{f}' 가 LLM 에서 온다")

        # SQL 은 파라미터 바인딩
        if t in POSTGRES_TYPES and p.get("operation") == "executeQuery":
            q = str(p.get("query", ""))
            if "{{" in q:
                rep.add("WARN", key, "sql", f"[{name}] 쿼리 본문에 표현식 보간 — $1 과 options.queryReplacement 로 바꾼다")

        # Chat Trigger 가 비공개면 게시해도 운영 채팅 URL(/webhook/<id>/chat)이 생기지 않는다 (n8n 2.x 실측: 404)
        if t.endswith("chatTrigger") and w.get("activate") and not p.get("public"):
            rep.add("WARN", key, "진입", f"[{name}] Chat Trigger 가 public 이 아니다 — 게시해도 채팅 URL 이 404. 편집기 테스트 전용이 아니면 public: true + 인증")
        if t in ("n8n-nodes-base.webhook",) or (t.endswith("chatTrigger") and p.get("public")):
            if p.get("authentication", "none") in ("none", None):
                lvl = "FAIL" if role in ("debug", "eval") else "WARN"
                rep.add(lvl, key, "진입", f"[{name}] 웹훅에 인증이 없다 — " + (
                    "debug · eval 웹훅은 Header Auth 필수 (n8nctl.py call 이 DEBUG_WEBHOOK_TOKEN 을 보낸다)" if lvl == "FAIL"
                    else "운영 전 D-03 7절의 인증을 건다"))
        # 진입 URL 은 webhookId(채팅) · path(웹훅)로 정해진다. 없으면 import 할 때마다 URL 이 바뀐다
        if t.endswith("chatTrigger") and not n.get("webhookId"):
            rep.add("FAIL", key, "진입", f"[{name}] webhookId 가 없다 — 고정 UUID 를 넣는다 (채팅 URL 이 배포마다 바뀐다)")
        if t == "n8n-nodes-base.webhook":
            if not p.get("path"):
                rep.add("FAIL", key, "진입", f"[{name}] path 가 없다 — 고정 경로를 넣는다")
            if role in ("debug", "eval") and p.get("responseMode", "onReceived") == "onReceived":
                rep.add("FAIL", key, "진입", f"[{name}] responseMode 가 onReceived — 결과가 응답으로 오지 않아 n8nctl.py call 이 결과를 저장할 수 없다 (lastNode)")

        # 분기 출력 미연결 = 숨은 출구
        if t == "n8n-nodes-base.if" and name not in subnodes:
            outs = (conns.get(name) or {}).get("main") or []
            if len(outs) < 2 or any(not o for o in outs[:2]):
                rep.add("WARN", key, "G-A4", f"[{name}] IF 의 한쪽 출력이 비어 있다 — 그 갈래는 조용히 끝난다")

    # G-A4 — 단일 진입 · 단일 출구
    live = {k: v for k, v in nodes.items() if v.get("type") != STICKY and not v.get("disabled") and k not in subnodes}
    triggers = [k for k, v in live.items() if is_trigger(v) and v.get("type") != "n8n-nodes-base.manualTrigger"]
    terminals = [k for k in live if not any(o for o in ((conns.get(k) or {}).get("main") or []))]
    level = "FAIL" if role == "main" else "WARN"
    if role in ("main", "agent", "tool"):
        if len(triggers) != 1:
            rep.add(level, key, "G-A4", f"진입 트리거가 {len(triggers)}개: {triggers}")
        if len(terminals) != 1:
            rep.add(level, key, "G-A4", f"출구 노드가 {len(terminals)}개: {terminals} — Merge 후 단일 출구 노드로 모은다")

    # 실행 기록 — 모든 워크플로우 (sql/07_exec_log.sql · n8n/tools/add_exec_log.py)
    # 트리거 바로 뒤에 [LOG] 시작 준비, 마지막 출구가 [LOG] 출구 복원이어야 실행 1건이 시작 · 종료 한 줄씩 남는다
    log_fix = "python n8n/tools/add_exec_log.py --apply 로 다시 넣는다"
    missing = [n for n in ("[LOG] 시작 기록", "[LOG] 종료 기록", "[LOG] 입력 복원", "[LOG] 출구 복원") if n not in live]
    if missing:
        rep.add("FAIL", key, "실행기록", f"실행 기록 노드가 없다: {missing} — {log_fix}")
    else:
        bad_start = [t for t in triggers if [x.get("node") for o in ((conns.get(t) or {}).get("main") or []) for x in (o or [])] != ["[LOG] 시작 준비"]]
        if bad_start:
            rep.add("FAIL", key, "실행기록", f"트리거 {bad_start} 가 [LOG] 시작 준비로 바로 이어지지 않는다 — {log_fix}")
        if terminals != ["[LOG] 출구 복원"]:
            rep.add("FAIL", key, "실행기록", f"마지막 출구가 [LOG] 출구 복원이 아니다: {terminals} — 출구 뒤에 노드를 붙였으면 {log_fix}")


def collect_design_ids(src):
    ids = set()
    for n in src.get("nodes", []):
        mm = DESIGN_ID_IN_NAME.match(n.get("name", ""))
        if mm:
            ids.add(mm.group(1))
        mm = DESIGN_ID_IN_NOTES.match(n.get("notes", "") or "")
        if mm:
            ids.add(mm.group(1))
    return ids


def doc_ids(fname, pattern):
    p = DOCS / fname
    if not p.exists():
        return None
    return set(re.findall(pattern, p.read_text(encoding="utf-8")))


def cmd_check(a):
    m = manifest()
    conf = env_conf(a.env)
    rep = Report()
    all_ids = set()
    wkeys = {w["key"] for w in m["workflows"]}
    for w in workflows_for_env(m, a.env):
        src = load_src(w)
        check_workflow(w, src, m, conf, rep)
        all_ids |= collect_design_ids(src)
        for kind, k in markers_in(src):
            ok = {
                "PROMPT": lambda: read_prompt(k) is not None,
                "VAR": lambda: k in conf.get("vars", {}),
                "CRED": lambda: k in conf.get("credentials", {}),
                "WF": lambda: k in wkeys,
            }[kind]()
            if not ok:
                rep.add("FAIL", w["key"], "marker", f"@@{kind}:{k}@@ 를 풀 수 없다")
                continue
            # 템플릿 자리표시자가 남아 있으면 배포는 되고 실행에서 깨진다
            val = conf.get("vars", {}).get(k) if kind == "VAR" else (conf.get("credentials", {}).get(k, {}).get("name") if kind == "CRED" else None)
            if isinstance(val, str) and val.strip().startswith("{"):
                rep.add("FAIL", w["key"], "env", f"n8n/env/{a.env}.json 의 {kind.lower()} {k} 가 자리표시자({val}) — D-03 확정값으로 채운다")

    for k in missing_required_vars(conf):
        rep.add("FAIL", "-", "env", f"n8n/env/{a.env}.json 의 vars {k} 가 비어 있다 — require_vars 항목은 비워 두고 배포하지 않는다")

    # 설계 ID <-> 워크플로우 대조 (D-16 2절) — 설계서가 작성된 뒤(--design)에만 돈다
    id_rows = []
    targets = (("에이전트흐름설계서.md", r"\bN-\d{2}\b", "N-", "D-12 노드"),
               ("툴스키마정의서.md", r"\bTOOL-\d{3}\b", "TOOL-", "D-10 툴")) if a.design else ()
    for fname, pat, prefix, label in targets:
        d = doc_ids(fname, pat)
        if d is None:
            rep.add("FAIL", "-", "D-16 대조", f"03.구현문서/{fname} 이 없다")
            continue
        code = {i for i in all_ids if i.startswith(prefix)}
        for i in sorted(d - code):
            rep.add("FAIL", "-", "D-16 대조", f"{label} {i} 가 문서에만 있다")
        for i in sorted(code - d):
            rep.add("FAIL", "-", "D-16 대조", f"{label} {i} 가 워크플로우에만 있다 — 설계서에 추가")
        id_rows.append((label, len(d), len(code & d)))

    if a.json:
        print(json.dumps({"rows": rep.rows, "design_ids": sorted(all_ids), "id_match": id_rows}, ensure_ascii=False, indent=2))
    else:
        for lvl, wf, rule, msg in rep.rows:
            print(f"{lvl:4} | {wf:18} | {rule:16} | {msg}")
        for label, nd, nm in id_rows:
            print(f"INFO | {'-':18} | D-16 대조         | {label}: 문서 {nd}개 중 {nm}개 워크플로우에 존재")
        print(f"\n결과: FAIL {len(rep.fails)} · WARN {sum(1 for r in rep.rows if r[0]=='WARN')}")
    sys.exit(1 if rep.fails else 0)


# --------------------------------------------------------------------------- order / build

def cmd_order(a):
    m = manifest()
    order, deps = topo_order(m, a.env)
    for i, k in enumerate(order, 1):
        print(f"{i:2}. {k:24} <- {', '.join(sorted(deps[k])) or '-'}")


def cmd_build(a):
    m = manifest()
    conf = env_conf(a.env)
    if missing_required_vars(conf):
        die(f"n8n/env/{a.env}.json vars {missing_required_vars(conf)} 가 비어 있다 — require_vars 를 채운 뒤 배포한다")
    lock = load_lock(a.env)
    order, deps = topo_order(m, a.env)
    out = N8N / "dist" / a.env
    out.mkdir(parents=True, exist_ok=True)
    wmap = {w["key"]: w for w in m["workflows"]}
    lines = []
    for i, k in enumerate(order, 1):
        w = wmap[k]
        r = Renderer(a.env, conf, lock, strict_wf=False)
        body = normalize(r.render(load_src(w)), display_name(m, w))
        pending = sorted(x for kind, x in r.unresolved if kind == "WF")
        other = sorted(f"{kind}:{x}" for kind, x in r.unresolved if kind != "WF")
        if other:
            die(f"{k}: 풀리지 않은 마커 {other} — check 를 먼저 통과시킨다")
        target = out / f"{i:02d}_{k}.json"
        if pending:
            target.unlink(missing_ok=True)  # 마커가 남은 파일은 import 하면 깨진다 — 내보내지 않는다
        else:
            save_json(target, body)
        for wmsg in sorted(set(r.warnings)):
            print(f"  경고 {k}: {wmsg}")
        state = "준비됨" if not pending else f"대기(파일 미생성) — 먼저 import 하고 ID 를 lock 에 기록: {pending}"
        lines.append(f"{i:02d}_{k}.json  {state}")
    (out / "_import_order.txt").write_text(
        "n8n 화면 > Import from File 로 아래 순서대로 올린다.\n"
        "'대기' 파일은 앞 단계 워크플로우의 ID 를 `n8nctl.py lock key=ID` 로 기록한 뒤 build 를 다시 돌려 만든다.\n\n"
        + "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n출력: {out.relative_to(ROOT)}")


# --------------------------------------------------------------------------- API

def dotenv():
    p = ROOT / ".env"
    vals = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


class Api:
    def __init__(self, env: str):
        dv = dotenv()
        suffix = "" if env == "dev" else f"_{env.upper()}"
        self.base = (os.environ.get(f"N8N_BASE_URL{suffix}") or dv.get(f"N8N_BASE_URL{suffix}") or "").rstrip("/")
        self.key = os.environ.get(f"N8N_API_KEY{suffix}") or dv.get(f"N8N_API_KEY{suffix}") or ""
        if not self.base or not self.key:
            die(f".env 에 N8N_BASE_URL{suffix} · N8N_API_KEY{suffix} 가 필요하다")

    def call(self, method, path, body=None):
        req = urllib.request.Request(
            f"{self.base}/api/v1{path}", method=method,
            data=None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"X-N8N-API-KEY": self.key, "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read().decode("utf-8")
                return r.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            return e.code, {"error": e.read().decode("utf-8", "replace")[:500]}
        except urllib.error.URLError as e:
            die(f"n8n 에 접속하지 못했다 ({self.base}): {e.reason}")


def cmd_deploy(a):
    m = manifest()
    conf = env_conf(a.env)
    if missing_required_vars(conf):
        die(f"n8n/env/{a.env}.json vars {missing_required_vars(conf)} 가 비어 있다 — require_vars 를 채운 뒤 배포한다")
    lock = load_lock(a.env)
    order, deps = topo_order(m, a.env)
    wmap = {w["key"]: w for w in m["workflows"]}
    publish = publish_set(m, a.env, deps)
    api = None if a.dry_run else Api(a.env)
    failed = []
    for k in order:
        w = wmap[k]
        r = Renderer(a.env, conf, lock, strict_wf=True)
        body = normalize(r.render(load_src(w)), display_name(m, w))
        if r.unresolved:
            die(f"{k}: 풀리지 않은 마커 {sorted(r.unresolved)}")
        missing_cred = [x for x in r.warnings if "credentials" in x]
        if missing_cred and a.dry_run:
            print(f"  경고 {k}: {missing_cred[0]}")
        elif missing_cred:
            die(f"{k}: {missing_cred[0]} — 배포 전에 n8n/env/{a.env}.json 에 credential ID 를 채운다")
        wid = lock["workflows"].get(k)
        if a.dry_run:
            pub = "  + 게시" + ("" if wmap[k].get("activate") else " (호출하는 워크플로우가 게시되므로)") if k in publish else ""
            print(f"[dry-run] {'PUT ' + wid if wid else 'POST'}  {k}  ({len(body['nodes'])} nodes){pub}")
            lock["workflows"].setdefault(k, f"<dry-run:{k}>")
            continue
        status, res = (api.call("PUT", f"/workflows/{wid}", body) if wid else (404, {}))
        if wid and status == 404:
            print(f"  {k}: lock 의 ID {wid} 가 인스턴스에 없다 — 새로 만든다")
        if status == 404:
            status, res = api.call("POST", "/workflows", body)
            if status >= 300:
                die(f"{k} 생성 실패 ({status}): {res}")
            wid = res["id"]
            lock["workflows"][k] = wid
            save_json(lock_path(a.env), lock)  # 다음 워크플로우가 이 ID 를 쓴다 — 바로 기록
            print(f"생성  {k:24} id={wid}")
        elif status >= 300:
            die(f"{k} 갱신 실패 ({status}): {res}")
        else:
            print(f"갱신  {k:24} id={wid}")
        if k in publish:
            # n8n 2.x: 갱신(PUT)은 초안만 바꾼다. 다시 게시해야 실행되는 버전이 바뀐다.
            # 또한 게시된 워크플로우가 부르는 서브워크플로우는 먼저 게시돼 있어야 한다 (의존 순서로 돌기 때문에 성립).
            st, res = api.call("POST", f"/workflows/{wid}/activate")
            if st < 300:
                print(f"      게시(활성화) 성공")
            else:
                print(f"      게시(활성화) 실패 ({st}) {res}")
                failed.append(k)
    if not a.dry_run:
        print(f"\nlock: {lock_path(a.env).relative_to(ROOT)}")
    if failed:
        die(f"게시 실패: {failed} — 배포가 끝나지 않았다", code=1)


def publish_set(m, env, deps):
    """activate: true 인 워크플로우와, 그것이 (간접적으로라도) 부르는 서브워크플로우 전부."""
    keys = {w["key"] for w in workflows_for_env(m, env)}
    todo = [w["key"] for w in workflows_for_env(m, env) if w.get("activate")]
    out = set()
    while todo:
        k = todo.pop()
        if k in out or k not in keys:
            continue
        out.add(k)
        todo.extend(deps.get(k, ()))
    return out


def cmd_pull(a):
    m = manifest()
    conf = env_conf(a.env)
    lock = load_lock(a.env)
    api = Api(a.env)
    id2key = {v: k for k, v in lock["workflows"].items()}
    cred_by_id = {c.get("id"): k for k, c in conf.get("credentials", {}).items() if c.get("id")}
    prompts = {p.stem: read_prompt(p.stem) for p in PROMPTS.glob("*.md")} if PROMPTS.exists() else {}
    out = N8N / "pull" / a.env
    for w in workflows_for_env(m, a.env):
        k = w["key"]
        wid = lock["workflows"].get(k)
        if not wid:
            print(f"건너뜀 {k}: lock 에 ID 없음")
            continue
        st, res = api.call("GET", f"/workflows/{wid}")
        if st >= 300:
            print(f"실패 {k} ({st})")
            continue
        notes = []
        raw_nodes = copy.deepcopy(res.get("nodes", []))
        raw_conns = copy.deepcopy(res.get("connections", {}))
        for n in res.get("nodes", []):
            for ctype, cv in (n.get("credentials") or {}).items():
                ck = cred_by_id.get((cv or {}).get("id"))
                n["credentials"][ctype] = f"@@CRED:{ck}@@" if ck else cv
                if not ck:
                    notes.append(f"[{n['name']}] credential {cv} 가 env 맵에 없다")
            p = n.get("parameters", {})
            wf = p.get("workflowId")
            if isinstance(wf, dict) and wf.get("value") in id2key:
                wf["value"] = f"@@WF:{id2key[wf['value']]}@@"
                wf["mode"] = "id"
                wf.pop("cachedResultName", None); wf.pop("cachedResultUrl", None)
            sm = (p.get("options") or {}).get("systemMessage")
            if isinstance(sm, str):
                body = sm[1:] if sm.startswith("=") else sm
                hit = next((name for name, txt in prompts.items() if txt is not None and txt == body), None)
                if hit:
                    p["options"]["systemMessage"] = ("=" if sm.startswith("=") else "") + f"@@PROMPT:{hit}@@"
                else:
                    notes.append(f"[{n['name']}] systemMessage 가 prompts/ 어느 파일과도 다르다 — UI 에서 바뀌었다. D-11 을 먼저 고치고 prompts/ 를 갱신한다")
        src = load_src(w)
        before = {n["name"] for n in src.get("nodes", [])}
        after = {n["name"] for n in res.get("nodes", [])}
        for x in sorted(after - before):
            notes.append(f"인스턴스에만 있는 노드: {x}")
        for x in sorted(before - after):
            notes.append(f"src 에만 있는 노드: {x}")
        notes += diff_against_src(w, src, raw_nodes, raw_conns, conf, lock, a.env)
        save_json(out / f"{k}.json", {kk: res.get(kk) for kk in ("name", "nodes", "connections", "settings")})
        print(f"{k}: {out.relative_to(ROOT)}/{k}.json" + ("".join(f"\n    - {x}" for x in notes) if notes else "  (차이 없음)"))
    print("\npull 은 src 를 덮어쓰지 않는다. 차이를 검토한 뒤 n8n/workflows/src/ 에 반영하고 check 를 다시 돌린다.")


def _canon(v):
    """n8n 이 저장하면서 채우는 빈 값(빈 options 등)을 비교에서 뺀다."""
    if isinstance(v, dict):
        out = {k: _canon(x) for k, x in v.items() if k not in ("cachedResultName", "cachedResultUrl")}
        return {k: x for k, x in out.items() if x not in ({}, [], None, "")}
    if isinstance(v, list):
        return [_canon(x) for x in v]
    return v


def diff_against_src(w, src, raw_nodes, raw_conns, conf, lock, env):
    """인스턴스 상태를 '렌더링한 src' 와 노드 파라미터 · credential · 연결 단위로 비교한다."""
    r = Renderer(env, conf, lock, strict_wf=False)
    rendered = normalize(r.render(src), "")
    want = {n["name"]: n for n in rendered["nodes"]}
    out = []
    for n in raw_nodes:
        s = want.get(n["name"])
        if not s:
            continue
        for field in ("parameters", "credentials", "disabled", "typeVersion"):
            if json.dumps(_canon(s.get(field)), sort_keys=True, ensure_ascii=False) != json.dumps(_canon(n.get(field)), sort_keys=True, ensure_ascii=False):
                out.append(f"[{n['name']}] {field} 가 src 와 다르다")
    if json.dumps(_canon(rendered["connections"]), sort_keys=True) != json.dumps(_canon(raw_conns), sort_keys=True):
        out.append("연결(connections)이 src 와 다르다")
    return out


def cmd_call(a):
    """dev 전용 웹훅 워크플로우(측정 · 평가 · debug)를 호출하고 응답을 n8n/runs/<env>/ 에 저장한다.
    n8n 공개 API 에는 워크플로우 실행 엔드포인트가 없다 — AI 가 실행하려면 Webhook 트리거여야 한다."""
    import glob
    import datetime
    m = manifest()
    w = next((x for x in m["workflows"] if x["key"] == a.key), None) or die(f"manifest 에 없는 key: {a.key}")
    hooks = [n for n in load_src(w).get("nodes", []) if n.get("type") == "n8n-nodes-base.webhook"]
    if not hooks:
        die(f"{a.key} 에 Webhook 트리거가 없다 — 수동 트리거 워크플로우는 AI 가 실행할 수 없다. "
            "dev 전용 Webhook(Header Auth, responseMode lastNode)으로 만든다 (n8n-track/README 5.2)")
    hp = hooks[0]["parameters"]
    dv = dotenv()
    suffix = "" if a.env == "dev" else f"_{a.env.upper()}"
    base = (os.environ.get(f"N8N_WEBHOOK_BASE{suffix}") or dv.get(f"N8N_WEBHOOK_BASE{suffix}")
            or os.environ.get(f"N8N_BASE_URL{suffix}") or dv.get(f"N8N_BASE_URL{suffix}") or "").rstrip("/")
    if not base:
        die(f".env 에 N8N_WEBHOOK_BASE{suffix} 또는 N8N_BASE_URL{suffix} 가 필요하다")
    body = json.loads(a.json) if a.json else {}
    if a.files:
        docs = []
        for pat in a.files:
            for f in sorted(glob.glob(pat)):
                docs.append({"name": Path(f).name, "content": Path(f).read_text(encoding="utf-8")})
        if not docs:
            die(f"--files 에 맞는 파일이 없다: {a.files}")
        body["documents"] = docs
    headers = {"Content-Type": "application/json"}
    if hp.get("authentication") == "headerAuth":
        name = dv.get("DEBUG_WEBHOOK_HEADER") or os.environ.get("DEBUG_WEBHOOK_HEADER") or "X-Debug-Token"
        token = dv.get("DEBUG_WEBHOOK_TOKEN") or os.environ.get("DEBUG_WEBHOOK_TOKEN")
        if not token:
            die(".env 에 DEBUG_WEBHOOK_TOKEN 이 필요하다 (n8n Header Auth credential 의 값과 같게)")
        headers[name] = token
    method = hp.get("httpMethod", "GET")
    url = f"{base}/webhook/{hp.get('path')}"
    req = urllib.request.Request(url, method=method, headers=headers,
                                 data=None if method == "GET" else json.dumps(body, ensure_ascii=False).encode("utf-8"))
    started = datetime.datetime.now()
    try:
        with urllib.request.urlopen(req, timeout=a.timeout) as r:
            status, raw = r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read().decode("utf-8", "replace")
    except urllib.error.URLError as e:
        die(f"호출 실패 ({url}): {e.reason}")
    try:
        resp = json.loads(raw)
    except json.JSONDecodeError:
        resp = raw
    out = N8N / "runs" / a.env / f"{a.key}_{started:%Y%m%d_%H%M%S}.json"
    save_json(out, {"workflow": a.key, "url": url, "requested_at": started.isoformat(timespec="seconds"),
                    "status": status, "request_keys": sorted(body.keys()),
                    "documents": [d["name"] for d in body.get("documents", [])], "response": resp})
    print(f"HTTP {status}  ->  {out.relative_to(ROOT)}")
    if status == 404:
        print("  404 — 워크플로우가 게시되지 않았거나, 게시 직후 웹훅 등록 전이다 (수 초 뒤 재시도)")
    sys.exit(0 if status < 300 else 1)


def cmd_lock(a):
    lock = load_lock(a.env)
    keys = {w["key"] for w in manifest()["workflows"]}
    for pair in a.pairs:
        if "=" not in pair:
            die(f"형식은 key=ID: {pair}")
        k, v = pair.split("=", 1)
        if k not in keys:
            die(f"manifest 에 없는 key: {k}")
        if not re.fullmatch(r"[A-Za-z0-9]{8,32}", v.strip()):
            die(f"{k} 의 ID 가 n8n 워크플로우 ID 형식이 아니다: {v!r} — 화면 주소 /workflow/<ID> 의 <ID> 를 넣는다")
        v = v.strip()
        lock["workflows"][k] = v
    save_json(lock_path(a.env), lock)
    print(json.dumps(lock, ensure_ascii=False, indent=2))


# --------------------------------------------------------------------------- handoff

TABLE_RE = re.compile(r"\b(?:FROM|INTO|UPDATE|JOIN)\s+([A-Za-z_][\w.]*)", re.I)


def trigger_info(n):
    t, p = n.get("type", ""), n.get("parameters", {})
    if t == "n8n-nodes-base.webhook":
        auth = p.get("authentication", "none")
        return f"Webhook {p.get('httpMethod', 'GET')} /webhook/{p.get('path', '?')} · 인증 {auth}"
    if t.endswith("chatTrigger"):
        pub = "공개(hosted chat)" if p.get("public") else "비공개(n8n 화면 · 위젯 연결 필요)"
        return f"Chat Trigger · /webhook/{n.get('webhookId', '?')}/chat · {pub}"
    if t.endswith("scheduleTrigger"):
        return f"Schedule {json.dumps(p.get('rule', {}), ensure_ascii=False)}"
    if t.endswith("executeWorkflowTrigger"):
        vals = ((p.get("workflowInputs") or {}).get("values") or [])
        return "서브워크플로우 입력: " + (", ".join(v.get("name", "?") for v in vals) or "-")
    if t.endswith("manualTrigger"):
        return "수동 실행"
    return t.split(".")[-1]


def collect_handoff(m, conf, lock, env):
    order, deps = topo_order(m, env)
    wmap = {w["key"]: w for w in m["workflows"]}
    excluded = [w["key"] for w in m["workflows"] if env not in w.get("envs", ["dev", "prod"])]
    wf_rows, creds, tables, prompts, vars_used = [], {}, {}, {}, {}
    for i, k in enumerate(order, 1):
        w, src = wmap[k], load_src(wmap[k])
        nodes, _, subnodes = graph_info(src)
        trig = [trigger_info(n) for n in nodes.values() if is_trigger(n)]
        wf_rows.append({
            "seq": i, "key": k, "name": display_name(m, w), "role": w.get("role", ""),
            "activate": bool(w.get("activate")), "deps": sorted(deps[k]),
            "triggers": trig, "nodes": len(nodes), "id": lock.get("workflows", {}).get(k, ""),
        })
        for n in nodes.values():
            for ctype, cv in (n.get("credentials") or {}).items():
                mm = MARK.fullmatch(cv) if isinstance(cv, str) else None
                ck = mm.group(2) if mm else f"(하드코딩) {cv}"
                c = creds.setdefault(ck, {"types": set(), "users": set()})
                c["types"].add(ctype)
                c["users"].add(f"{k} / {n['name']}")
            p = n.get("parameters", {})
            if n.get("type") in POSTGRES_TYPES:
                for tb in TABLE_RE.findall(str(p.get("query", ""))):
                    tables.setdefault(tb, set()).add(f"{k} / {n['name']}")
            tn = p.get("tableName")
            tn = tn.get("value") if isinstance(tn, dict) else tn
            if isinstance(tn, str) and tn:
                tables.setdefault(tn, set()).add(f"{k} / {n['name']}")
        for kind, key in markers_in(src):
            if kind == "PROMPT":
                prompts.setdefault(key, set()).add(k)
            elif kind == "VAR":
                vars_used.setdefault(key, set()).add(k)
    created = set()
    if (ROOT / "sql").exists():
        for f in (ROOT / "sql").glob("*.sql"):
            for t in re.findall(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z_][\w.]*)", f.read_text(encoding="utf-8"), re.I):
                created.add(t.split(".")[-1].lower())
    cred_rows = []
    for ck, c in sorted(creds.items()):
        e = conf.get("credentials", {}).get(ck, {})
        cred_rows.append({"key": ck, "n8n_types": sorted(c["types"]), "name": e.get("name", ""),
                          "id_filled": bool(e.get("id")), "used_by": sorted(c["users"])})
    return {
        "env": env, "project": m.get("project", ""), "workflows": wf_rows, "excluded": excluded,
        "credentials": cred_rows,
        "tables": [{"table": t, "in_sql": t.split(".")[-1].lower() in created, "used_by": sorted(u)} for t, u in sorted(tables.items())],
        "prompts": [{"name": p, "file": f"prompts/{p}.md", "exists": read_prompt(p) is not None, "used_by": sorted(u)}
                    for p, u in sorted(prompts.items())],
        "vars": [{"name": v, "value": conf.get("vars", {}).get(v), "used_by": sorted(u)} for v, u in sorted(vars_used.items())],
        "sql_files": sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "sql").glob("*.sql")) if (ROOT / "sql").exists() else [],
        "session_fields": m.get("session_fields", []),
    }


def handoff_md(h):
    L = [f"<!-- n8nctl.py handoff --env {h['env']} 가 생성 — 손으로 고치지 않는다. 다시 생성한다 -->",
         f"# 실행 인벤토리 — {h['project']} · env={h['env']}", ""]
    L += ["## A. 워크플로우 — 이 순서로 올린다", "",
          "| 순서 | key | n8n 이름 | role | 진입 | 의존 | 활성화 | 배포 ID |", "|---|---|---|---|---|---|---|---|"]
    for w in h["workflows"]:
        L.append(f"| {w['seq']} | `{w['key']}` | {w['name']} | {w['role']} | {'<br>'.join(w['triggers']) or '-'} | "
                 f"{', '.join(w['deps']) or '-'} | {'예' if w['activate'] else '-'} | {w['id'] or '(미배포)'} |")
    if h["excluded"]:
        L += ["", f"이 환경에 배포하지 않는 워크플로우: {', '.join(f'`{x}`' for x in h['excluded'])}"]
    L += ["", "## B. Credential — n8n 화면에서 직접 만든다", "",
          "| key | n8n credential 타입 | 이름 (env 파일) | env 에 ID 기록 | 쓰는 노드 |", "|---|---|---|---|---|"]
    for c in h["credentials"]:
        L.append(f"| `{c['key']}` | {', '.join(c['n8n_types'])} | {c['name'] or '(미기재)'} | "
                 f"{'됨' if c['id_filled'] else '**안 됨**'} | {'<br>'.join(c['used_by'])} |")
    L += ["", "## C. DB 테이블 — 워크플로우가 읽고 쓰는 것", "",
          "| 테이블 | sql/ 에 CREATE TABLE | 쓰는 노드 |", "|---|---|---|"]
    L += [f"| `{t['table']}` | {'있음' if t['in_sql'] else '**없음**'} | {'<br>'.join(t['used_by'])} |" for t in h["tables"]] or ["| (없음) | | |"]
    L += ["", f"`sql/` 파일: {', '.join(f'`{s}`' for s in h['sql_files']) or '(없음)'}",
          "", "> **없음** 인 테이블은 ① 노드가 첫 실행 때 스스로 만드는 테이블인지(Chat Memory · PGVector 등 — D-07 에 근거) "
          "② 시드팩이 만드는지 확인하고, 둘 다 아니면 실행 전에 만들어야 한다."]
    L += ["", "## D. 프롬프트 · 설정값", "", "| 프롬프트 | 파일 | 존재 | 쓰는 워크플로우 |", "|---|---|---|---|"]
    L += [f"| `{p['name']}` | `{p['file']}` | {'예' if p['exists'] else '**없음**'} | {', '.join(p['used_by'])} |" for p in h["prompts"]] or ["| (없음) | | | |"]
    L += ["", "| vars | 값 | 쓰는 워크플로우 |", "|---|---|---|"]
    L += [f"| `{v['name']}` | {v['value']!r} | {', '.join(v['used_by'])} |" for v in h["vars"]] or ["| (없음) | | |"]
    L += ["", f"세션에서 주입하는 식별자(G-A3): {', '.join(f'`{s}`' for s in h['session_fields']) or '(없음)'}", ""]
    return "\n".join(L)


def cmd_handoff(a):
    m = manifest()
    h = collect_handoff(m, env_conf(a.env), load_lock(a.env), a.env)
    if a.json:
        print(json.dumps(h, ensure_ascii=False, indent=2))
        return
    out = N8N / "dist" / a.env / "handoff.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(handoff_md(h), encoding="utf-8")
    miss = [c["key"] for c in h["credentials"] if not c["id_filled"]]
    print(f"출력: {out.relative_to(ROOT)}  (워크플로우 {len(h['workflows'])} · credential {len(h['credentials'])} · 테이블 {len(h['tables'])})")
    if miss:
        print(f"  ID 미기록 credential: {miss}")


def main():
    ap = argparse.ArgumentParser(description="LLM-Agent-Framework n8n 트랙 도구")
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "order", "build", "deploy", "pull", "lock", "handoff", "call"):
        p = sp.add_parser(name)
        p.add_argument("--env", default="dev")
        if name == "call":
            p.add_argument("key")
            p.add_argument("--json", help="요청 본문 JSON 문자열")
            p.add_argument("--files", nargs="+", help="본문 documents 로 보낼 파일 (glob) — 예: data/raw/*.md")
            p.add_argument("--timeout", type=int, default=600)
            continue
        if name in ("check", "handoff"):
            p.add_argument("--json", action="store_true")
        if name == "check":
            p.add_argument("--design", action="store_true", help="D-12 · D-10 설계 ID 와 워크플로우 대조 (D-16)")
        if name == "deploy":
            p.add_argument("--dry-run", action="store_true")
        if name == "lock":
            p.add_argument("pairs", nargs="+")
    a = ap.parse_args()
    if not (N8N / "manifest.json").exists():
        die("프로젝트 루트에서 실행한다 (n8n/manifest.json 이 없다)")
    {"check": cmd_check, "order": cmd_order, "build": cmd_build,
     "deploy": cmd_deploy, "pull": cmd_pull, "lock": cmd_lock, "handoff": cmd_handoff, "call": cmd_call}[a.cmd](a)


if __name__ == "__main__":
    main()
