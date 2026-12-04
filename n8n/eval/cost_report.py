"""F-048 비용 계측 — n8n 실행 기록의 LLM 노드 tokenUsage 를 모아 실행 1회당 토큰 · 비용을 낸다 (NFR-006)

    python n8n/eval/cost_report.py                       # dev · qna_core · order_check · daily_report 최근 20회씩
    python n8n/eval/cost_report.py --env prod --limit 50 --workflows qna_core

- 토큰: 실행 데이터 runData 의 언어 모델 노드(ai_languageModel 출력) tokenUsage(promptTokens · completionTokens)
- 모델: 배포된 워크플로우 정의의 그 노드 model 값(env vars 가 들어간 값)
- 단가: n8n/eval/prices.json (USD / 100만 토큰). 값이 null 이면 비용 = "측정 불가" — 0 으로 두지 않는다(F-048 예외)
- tokenUsage 가 없는 모델 호출이 하나라도 있으면 그 실행의 토큰 · 비용 = "측정 불가"
- 결과: n8n/runs/<env>/cost_report_<YYYYMMDD_HHMM>.json. API 키는 .env 에서 읽고 출력하지 않는다(NFR-015)
"""
import argparse, datetime, json, os, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
N8N = ROOT / "n8n"
NA = "측정 불가"


def env_value(key):
    if os.environ.get(key):
        return os.environ[key]
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')
    sys.exit(f"{key} 가 .env 에 없다")


def api(base, key, path):
    req = urllib.request.Request(base + path, headers={"X-N8N-API-KEY": key, "accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default="dev")
    ap.add_argument("--workflows", nargs="+", default=["qna_core", "order_check", "daily_report"])
    ap.add_argument("--limit", type=int, default=20)
    a = ap.parse_args()
    base = env_value("N8N_BASE_URL") if os.environ.get("N8N_BASE_URL") else "http://localhost:5678"
    key = env_value("N8N_API_KEY")
    lock = json.loads((N8N / "env" / f"{a.env}.lock.json").read_text(encoding="utf-8"))["workflows"]
    prices = json.loads((N8N / "eval" / "prices.json").read_text(encoding="utf-8"))["usd_per_mtok"]
    out = {"env": a.env, "generated_at": datetime.datetime.now().isoformat(timespec="seconds"), "prices": prices, "workflows": {}}
    for wk in a.workflows:
        wid = lock.get(wk)
        if not wid:
            out["workflows"][wk] = {"error": "lock 에 없음"}
            continue
        wf = api(base, key, f"/api/v1/workflows/{wid}")
        models = {}
        for n in wf["nodes"]:
            if "lmChat" in n["type"]:
                m = n["parameters"].get("model")
                models[n["name"]] = m.get("value") if isinstance(m, dict) else m
        ex = api(base, key, f"/api/v1/executions?workflowId={wid}&includeData=true&limit={a.limit}")["data"]
        rows = []
        for e in ex:
            rd = ((e.get("data") or {}).get("resultData") or {}).get("runData") or {}
            calls, missing = [], 0
            for node, runs in rd.items():
                if node not in models:
                    continue
                for r in runs:
                    item = (((r.get("data") or {}).get("ai_languageModel") or [[{}]])[0] or [{}])[0].get("json", {})
                    tu = item.get("tokenUsage") or item.get("tokenUsageEstimate")
                    if not tu:
                        missing += 1
                        continue
                    calls.append({"node": node, "model": models[node], "in": tu.get("promptTokens", 0), "out": tu.get("completionTokens", 0),
                                  "estimate": "tokenUsage" not in item})
            cost = 0.0
            for c in calls:
                p = prices.get(c["model"]) or {}
                if p.get("input") is None or p.get("output") is None:
                    cost = None
                    break
                cost += c["in"] / 1e6 * p["input"] + c["out"] / 1e6 * p["output"]
            measured = missing == 0
            rows.append({"execution_id": e["id"], "status": e.get("status"), "started_at": e.get("startedAt"), "llm_calls": len(calls) + missing,
                         "tokens_in": sum(c["in"] for c in calls) if measured else NA, "tokens_out": sum(c["out"] for c in calls) if measured else NA,
                         "cost_usd": round(cost, 6) if (measured and cost is not None) else NA, "calls": calls})
        ok = [r for r in rows if r["tokens_in"] != NA]
        costed = [r for r in ok if r["cost_usd"] != NA]
        out["workflows"][wk] = {
            "executions": len(rows), "measured": len(ok),
            "avg_tokens_in": round(sum(r["tokens_in"] for r in ok) / len(ok), 1) if ok else NA,
            "avg_tokens_out": round(sum(r["tokens_out"] for r in ok) / len(ok), 1) if ok else NA,
            # 단가가 빠진 실행이 하나라도 있으면 평균도 측정 불가 — LLM 을 안 부른 실행(0)만으로 평균을 내면 0 으로 보인다(G-A0, 32단계 실측)
            "avg_cost_usd": round(sum(r["cost_usd"] for r in costed) / len(costed), 6) if ok and len(costed) == len(ok) else NA,
            "rows": rows}
    d = N8N / "runs" / a.env
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"cost_report_{datetime.datetime.now():%Y%m%d_%H%M}.json"
    f.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    for wk, v in out["workflows"].items():
        if "error" in v:
            print(f"{wk:14} {v['error']}")
        else:
            print(f"{wk:14} 실행 {v['executions']} · 측정 {v['measured']} · 평균 입력 {v['avg_tokens_in']} · 출력 {v['avg_tokens_out']} · 평균 비용(USD) {v['avg_cost_usd']}")
    print("->", f.relative_to(ROOT))


if __name__ == "__main__":
    main()
