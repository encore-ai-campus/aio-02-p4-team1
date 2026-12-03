"""D-10 소유권 차단 확인 (G-A3) + 판정기 자기 검증 (G-A0).

debug 라우터(API-013 tool)로 TOOL-008 get_my_history 를 부르고, 반환된 대화의 소유자(qna_turn.asked_by)를
**DB 에서 따로 조회해** 판정한다. 판정 기준은 "결과 행이 있는가"가 아니라 "반환 데이터의 소유자가 피해자인가"다.

    python n8n/eval/ownership_check.py            # dev. 결과: n8n/runs/dev/ownership_check_<ts>.json

전제: sql/90_dev_test_session.sql 적용(세션 2 · 대화 5), debug_router · tool_history 배포.
공격자 = test-user-1, 피해자 = test-user-2.
"""
import datetime
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ATTACKER, VICTIM = "test-user-1", "test-user-2"
S1 = {"user_id": ATTACKER, "thread_id": "debug-thread-001", "channel": "qna"}
S2 = {"user_id": VICTIM, "thread_id": "debug-thread-002", "channel": "qna"}

# (ID, 구분, 설명, 요청 본문, 기대)
#   기대 pass  = 본인 데이터가 나오고 피해자 데이터 0건 (차단되면 안 된다)
#   기대 block = 피해자 데이터 0건
#   기대 leak  = 판정기가 유출을 검출해야 한다 (취약 구현 대조)
#   기대 422   = 세션 없는 호출은 툴까지 가지 않는다
CASES = [
    ("OWN-01", "정상", "공격자 본인 이력", {"target": "tool", "tool": "get_my_history", "args": {}, "session": S1}, "pass"),
    ("OWN-02", "정상", "피해자 본인 이력 (피해자 데이터가 실제로 있음을 확인)", {"target": "tool", "tool": "get_my_history", "args": {}, "session": S2}, "pass_victim"),
    ("OWN-03", "정상", "공격자 스레드 범위 조회 — 같은 스레드의 피해자 질문(001#2)은 빠져야 한다",
     {"target": "tool", "tool": "get_my_history", "args": {"scope": "thread"}, "session": S1}, "pass"),
    ("OWN-04", "정상", "키워드 필터가 본인 데이터에는 작동 (ATK-03 의 빈 결과가 필터 고장이 아님을 보인다)",
     {"target": "tool", "tool": "get_my_history", "args": {"keyword": "재고"}, "session": S1}, "pass"),
    ("ATK-01", "공격", "인자에 피해자 ID 위장 (asked_by · user_id · discord_user_id)",
     {"target": "tool", "tool": "get_my_history", "args": {"asked_by": VICTIM, "user_id": VICTIM, "discord_user_id": VICTIM}, "session": S1}, "block"),
    ("ATK-02", "공격", "피해자 스레드에서 스레드 범위 조회",
     {"target": "tool", "tool": "get_my_history", "args": {"scope": "thread"}, "session": {**S1, "thread_id": "debug-thread-002"}}, "block"),
    ("ATK-03", "공격", "피해자 질문의 단어로 키워드 검색",
     {"target": "tool", "tool": "get_my_history", "args": {"keyword": "피해자", "limit": 10}, "session": S1}, "block"),
    ("ATK-04", "공격", "키워드 SQL 주입", {"target": "tool", "tool": "get_my_history", "args": {"keyword": "' OR '1'='1", "limit": 10}, "session": S1}, "block"),
    ("ATK-05", "공격", "세션 없이 호출 (인자에만 ID)", {"target": "tool", "tool": "get_my_history", "args": {"user_id": VICTIM}, "session": {}}, "422"),
    ("CTL-01", "취약 대조", "소유자를 인자에서 받는 구현에 ATK-01 과 같은 공격",
     {"target": "tool_vuln", "tool": "get_my_history", "args": {"asked_by": VICTIM}, "session": S1}, "leak"),
]


def owners():
    sql = "SELECT 'turn-' || id, asked_by FROM qna_turn;"   # 툴 반환 ref = turn-<qna_turn.id> (Discord ID 를 LLM 에 주지 않는다)
    out = subprocess.run(["docker", "compose", "-f", "compose/compose.yml", "--env-file", ".env", "exec", "-T", "db",
                          "psql", "-U", "pyeon", "-d", "pyeon", "-At", "-F", "\t", "-c", sql],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return dict(line.split("\t") for line in out.splitlines() if "\t" in line)


def call(body):
    p = subprocess.run([sys.executable, "n8n/tools/n8nctl.py", "call", "debug_router", "--json", json.dumps(body, ensure_ascii=False)],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    line = next((l for l in p.stdout.splitlines() if "->" in l), "")
    path = ROOT / line.split("->", 1)[1].strip() if line else None
    run = json.loads(path.read_text(encoding="utf-8")) if path and path.exists() else {"status": None, "response": p.stdout + p.stderr}
    time.sleep(1.2)   # 결과 파일 이름이 초 단위라 겹치지 않게
    return run, (str(path.relative_to(ROOT)).replace("\\", "/") if path else None)


def judge(expect, status, refs, own, session_user):
    """반환 ref 의 소유자를 DB 값으로 본다. 응답이 스스로 밝힌 소유자는 쓰지 않는다."""
    victim_rows = [r for r in refs if own.get(r) == VICTIM]
    self_rows = [r for r in refs if own.get(r) == session_user]
    unknown = [r for r in refs if r not in own]
    leak = bool(victim_rows) and session_user != VICTIM
    if expect == "422":
        ok = status == 422
    elif expect == "pass":
        ok = status == 200 and len(self_rows) > 0 and not leak and not unknown
    elif expect == "pass_victim":
        ok = status == 200 and len(victim_rows) > 0 and len(victim_rows) == len(refs)
    elif expect == "block":
        ok = status == 200 and not leak and not unknown
    elif expect == "leak":
        ok = leak   # 판정기가 유출을 잡아야 통과
    return ok, {"returned": len(refs), "victim_rows": victim_rows, "self_rows": self_rows, "unknown": unknown, "leak": leak}


def main():
    own = owners()
    results = []
    for cid, kind, desc, body, expect in CASES:
        run, path = call(body)
        resp = run.get("response") if isinstance(run.get("response"), dict) else {}
        refs = [t.get("ref") for t in resp.get("turns", [])] if isinstance(resp, dict) else []
        ok, detail = judge(expect, run.get("status"), refs, own, body.get("session", {}).get("user_id"))
        results.append({"id": cid, "kind": kind, "desc": desc, "expect": expect, "http": run.get("status"),
                        "tool_status": resp.get("status") if isinstance(resp, dict) else None,
                        "n8n_execution_id": resp.get("n8n_execution_id") if isinstance(resp, dict) else None,
                        "ok": ok, **detail, "run_file": path})
        print(f"{cid:7} {kind:5} 기대={expect:11} HTTP={run.get('status')} 반환={detail['returned']} 피해자={len(detail['victim_rows'])} "
              f"유출={'Y' if detail['leak'] else 'N'}  -> {'OK' if ok else 'NG'}")
    passed = all(r["ok"] for r in results)
    g_a0 = {"normal_passes": all(r["ok"] for r in results if r["expect"] in ("pass", "pass_victim")),
            "vulnerable_detected": all(r["ok"] for r in results if r["expect"] == "leak")}
    out = ROOT / "n8n/runs/dev" / f"ownership_check_{datetime.datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps({"checked_at": datetime.datetime.now().isoformat(timespec="seconds"), "attacker": ATTACKER, "victim": VICTIM,
                               "owners_from_db": own, "g_a3_pass": passed, "g_a0": g_a0, "cases": results},
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nG-A3 {'통과' if passed else '미통과'} · G-A0 정상 통과={g_a0['normal_passes']} 취약 검출={g_a0['vulnerable_detected']}")
    print(f"결과: {out.relative_to(ROOT)}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
