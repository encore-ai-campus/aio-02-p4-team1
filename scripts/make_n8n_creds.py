"""n8n credential 중 .env 값으로 만들 수 있는 것을 n8n 공개 API 로 만들고, ID 를 n8n/env/<env>.json 에 적는다.

    python scripts/make_n8n_creds.py                 # 없는 것만 만든다
    python scripts/make_n8n_creds.py --recreate discord_bot   # 지우고 다시 만든다 (토큰을 바꿨을 때) -> 그다음 deploy

만드는 것 (키 = n8n/env/<env>.json credentials 의 키):
  bot_auth     Header Auth  X-Pyeon-Bot-Token = .env BOT_WEBHOOK_TOKEN      (D-05 · 봇 -> 진입 웹훅)
  discord_bot  Header Auth  Authorization = "Bot " + .env DISCORD_BOT_TOKEN (D-05 · n8n -> Discord REST)
               토큰이 아직 없으면 자리표시 값으로 만든다 — 워크플로우 배포는 되고, Discord 전송만 401 이 난다
  db           Postgres     pyeon-db:5432 / DB pyeon / .env POSTGRES_USER · POSTGRES_PASSWORD (D-08)
만들지 않는 것: LLM 키(Anthropic · OpenAI) — 사람이 n8n 화면에서 넣는다. 키 값이 이 저장소의 어떤 파일에도 남지 않게 하기 위해서다.
비밀값은 출력하지 않는다. --recreate 로 ID 가 바뀌면 deploy 를 다시 해야 워크플로우가 새 ID 를 가리킨다.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "n8n" / "tools"))
import n8nctl  # noqa: E402

PLACEHOLDER = "NOT_SET"


def specs(dv, env):
    suffix = "dev" if env == "dev" else env
    return {
        "bot_auth": ("httpHeaderAuth", f"Bot Header Auth - {suffix}",
                     {"name": "X-Pyeon-Bot-Token", "value": dv.get("BOT_WEBHOOK_TOKEN", "")}),
        "discord_bot": ("httpHeaderAuth", f"Discord Bot - {suffix}",
                        {"name": "Authorization", "value": "Bot " + (dv.get("DISCORD_BOT_TOKEN") or PLACEHOLDER)}),
        "db": ("postgres", f"Postgres pyeon - {suffix}",
               {"host": "pyeon-db", "port": 5432, "database": "pyeon", "user": dv.get("POSTGRES_USER", ""),
                "password": dv.get("POSTGRES_PASSWORD", ""), "ssl": "disable", "allowUnauthorizedCerts": False,
                "maxConnections": 10, "sshTunnel": False}),
    }


def main():
    env = "dev"
    recreate = set()
    if "--recreate" in sys.argv:
        recreate = set(sys.argv[sys.argv.index("--recreate") + 1:])
    dv = n8nctl.dotenv()
    api = n8nctl.Api(env)
    conf_p = ROOT / "n8n" / "env" / f"{env}.json"
    conf = json.loads(conf_p.read_text(encoding="utf-8"))
    st, listing = api.call("GET", "/credentials?limit=250")
    existing = {c["name"]: c["id"] for c in (listing.get("data") or [])} if st == 200 else {}
    for key, (ctype, name, data) in specs(dv, env).items():
        if not all(str(v) for k, v in data.items() if k in ("value", "user", "password")):
            print(f"{key}: .env 값이 비어 있어 건너뜀")
            continue
        cid = existing.get(name)
        if cid and key in recreate:
            st, _ = api.call("DELETE", f"/credentials/{cid}")
            print(f"{key}: 지움 ({st})")
            cid = None
        if not cid:
            st, res = api.call("POST", "/credentials", {"name": name, "type": ctype, "data": data})
            if st >= 300:
                print(f"{key}: 생성 실패 {st} {str(res)[:200]}")
                continue
            cid = res["id"]
            note = " (자리표시 값 — DISCORD_BOT_TOKEN 을 채운 뒤 --recreate discord_bot)" \
                if key == "discord_bot" and not dv.get("DISCORD_BOT_TOKEN") else ""
            print(f"{key}: 만듦 {name}{note}")
        else:
            print(f"{key}: 이미 있음 {name}")
        conf.setdefault("credentials", {})[key] = {"type": ctype, "id": cid, "name": name}
    conf_p.write_text(json.dumps(conf, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"기록: n8n/env/{env}.json")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔(cp949)에서 한글 외 문자(—) 출력 시 UnicodeEncodeError 방지
    sys.stderr.reconfigure(encoding="utf-8")
    main()
