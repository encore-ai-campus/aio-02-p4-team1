"""새 PC에서 .env 를 만든다 — .env.example 을 복사하고 PC마다 새로 만들 비밀값을 무작위로 채운다.

    python scripts/make_env.py          # .env 가 없을 때만 만든다
    python scripts/make_env.py --force  # 있어도 비어 있는 값만 채운다 (기존 값은 바꾸지 않는다).
                                       .env.example 에 새로 생긴 키는 .env 끝에 덧붙인다

채우는 값: POSTGRES_PASSWORD · N8N_ENCRYPTION_KEY · DEBUG_WEBHOOK_TOKEN · BOT_WEBHOOK_TOKEN,
          N8N_BASE_URL · N8N_WEBHOOK_BASE (= http://localhost:5678)
채우지 않는 값: N8N_API_KEY (n8n 화면에서 발급) · LLM 키 (n8n credential 에만 넣는다) · Discord 토큰 (D-05)
비밀값은 화면에 출력하지 않는다.
"""
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE, ENV = ROOT / ".env.example", ROOT / ".env"

GEN = {
    "POSTGRES_PASSWORD": lambda: secrets.token_urlsafe(24),
    "N8N_ENCRYPTION_KEY": lambda: secrets.token_hex(32),
    "DEBUG_WEBHOOK_TOKEN": lambda: secrets.token_urlsafe(32),
    "BOT_WEBHOOK_TOKEN": lambda: secrets.token_urlsafe(32),
    "N8N_BASE_URL": lambda: "http://localhost:5678",
    "N8N_WEBHOOK_BASE": lambda: "http://localhost:5678",
}


def main():
    force = "--force" in sys.argv
    if ENV.exists() and not force:
        print(".env 가 이미 있다. 비어 있는 값만 채우려면 --force")
        return
    lines = (ENV if ENV.exists() else EXAMPLE).read_text(encoding="utf-8").splitlines()
    filled = []
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in GEN and line.strip() == key + "=":
            lines[i] = f"{key}={GEN[key]()}"
            filled.append(key)
    if ENV.exists():
        have = {l.split("=", 1)[0].strip() for l in lines if "=" in l and not l.lstrip().startswith("#")}
        added = []
        for line in EXAMPLE.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key = line.split("=", 1)[0].strip()
                if key not in have:
                    val = GEN[key]() if key in GEN and line.strip() == key + "=" else line.split("=", 1)[1]
                    lines.append(f"{key}={val}")
                    added.append(key)
        if added:
            print("덧붙임:", ", ".join(added))
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("채움:", ", ".join(filled) or "없음")
    print("남은 일: N8N_API_KEY (n8n 화면 Settings > n8n API)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔(cp949)에서 한글 외 문자(—) 출력 시 UnicodeEncodeError 방지
    sys.stderr.reconfigure(encoding="utf-8")
    main()
