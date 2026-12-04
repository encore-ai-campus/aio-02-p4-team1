"""팀 모의 POS 판매(PYEON-AI-JUMP/data/mock_pos_sales/<기간>/)를 pyeon DB 에 적재한다 — 발주 엔진 입력용(2026-12-03).

- 입력: <기간>/mock_pos_sales_<기간>_raw.csv (판매 시각 KST · 모의 주문 ID · 상품 코드 · 수량 · 단가). 팀 저장소 파일은 읽기만 한다
- 검증(적재 전): 원본 SHA-256 = 팀 검증 요약(validation_summary_*.md)의 '원본 CSV SHA-256' · 행 수 · 수량 합 = 일 집계 CSV 합 · 날짜가 폴더 이름 기간 안
- 출력: mock_sales_period 1행 + mock_pos_sale N행 (sql/06_mock_pos_sale.sql). 같은 source 는 지우고 다시 넣는다(한 트랜잭션)
- TOOL-101(odoo_fetch_inputs)이 이 기간의 판매를 Odoo POS 대신 여기서 읽는다. 끄려면: UPDATE mock_sales_period SET active = false;

사용: python scripts/load_mock_pos_sales.py                      (미리보기 — 검증 결과만)
      python scripts/load_mock_pos_sales.py --apply              (적재)
      python scripts/load_mock_pos_sales.py --dir <폴더> --apply   (다른 기간 폴더)
DB 는 compose 의 db 서비스에 psql 로 넣는다(n8n 실행가이드 3절 명령과 같다). .env 값은 출력하지 않는다
"""
import csv
import hashlib
import io
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# 기획 폴더(정본)에서 실행하면 PYEON-AI-JUMP/data, 팀 저장소에서 실행하면 data (sync_to_team.py 가 scripts/ 로 보낸다)
TEAM = ROOT / "PYEON-AI-JUMP" if (ROOT / "PYEON-AI-JUMP" / "data").is_dir() else ROOT
DEFAULT = TEAM / "data" / "mock_pos_sales" / "2026-11-03_to_2026-12-02"


def main():
    args = sys.argv[1:]
    src_dir = Path(args[args.index("--dir") + 1]) if "--dir" in args else DEFAULT
    apply = "--apply" in args
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})_to_(\d{4}-\d{2}-\d{2})", src_dir.name)
    if not m:
        sys.exit(f"폴더 이름이 <시작>_to_<끝> 형식이 아니다: {src_dir.name}")
    date_from, date_to = m.group(1), m.group(2)
    raw = src_dir / f"mock_pos_sales_{src_dir.name}_raw.csv"
    daily = src_dir / f"mock_pos_sales_{src_dir.name}_daily.csv"
    summary = src_dir / f"validation_summary_{src_dir.name}.md"
    for f in (raw, daily, summary):
        if not f.is_file():
            sys.exit(f"파일 없음: {f}")
    source = "data/mock_pos_sales/" + src_dir.name

    # 1) 지문 — 팀 검증 요약과 같은 파일인가 (줄바꿈이 바뀌면 지문이 달라진다 — .gitattributes 가 고정)
    data = raw.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    want = re.search(r"원본 CSV SHA-256: `([0-9a-f]{64})`", summary.read_text(encoding="utf-8"))
    sha_ok = bool(want) and want.group(1) == sha

    # 2) 행 · 수량 · 기간
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    out, qty, bad = [], 0.0, []
    for i, r in enumerate(rows, 2):
        t = r["sale_datetime_kst"]
        if not (date_from <= t[:10] <= date_to) or not t.endswith("+09:00"):
            bad.append(f"{i}행 시각 {t}")
            continue
        q = float(r["sale_quantity"])
        qty += q
        out.append((t, r["order_id"], r["product_code"], r["sale_quantity"], r["unit_price_krw"]))
    dqty = sum(float(r["net_sales_quantity"]) for r in csv.DictReader(io.StringIO(daily.read_text(encoding="utf-8-sig"))))
    print(f"source {source} · 기간 {date_from} ~ {date_to}")
    print(f"원본 {len(rows)}행 · 수량 {qty:g} · 일 집계 수량 {dqty:g} · 기간 밖 {len(bad)}건")
    print(f"SHA-256 {'일치' if sha_ok else '불일치'} ({sha[:12]}… / 요약 {want.group(1)[:12] + '…' if want else '없음'})")
    problems = ([] if sha_ok else ["지문 불일치"]) + ([] if abs(qty - dqty) < 1e-6 else ["수량 합 불일치"]) + (["기간 밖 행: " + ", ".join(bad[:3])] if bad else [])
    if problems:
        sys.exit("적재하지 않는다 — " + " · ".join(problems))
    if not apply:
        print("미리보기 — 적재하려면 --apply")
        return

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")   # COPY 는 \r\n 과 끝 표시(\.) 줄을 섞으면 거부한다
    w.writerows([(source, *r) for r in out])
    sql = (
        "\\set ON_ERROR_STOP on\nBEGIN;\n"
        f"DELETE FROM mock_sales_period WHERE source = '{source}';\n"
        "INSERT INTO mock_sales_period (source, date_from, date_to, raw_sha256, lines, qty) VALUES "
        f"('{source}', '{date_from}', '{date_to}', '{sha}', {len(out)}, {qty:g});\n"
        "COPY mock_pos_sale (source, sold_at, order_ref, product_code, qty, unit_price) FROM STDIN WITH (FORMAT csv);\n"
        + buf.getvalue() + "\\.\n"
        f"SELECT count(*) AS lines, sum(qty) AS qty FROM mock_pos_sale WHERE source = '{source}';\n"
        "COMMIT;\n"
    )
    cmd = ["docker", "compose", "-f", "compose/compose.yml", "--env-file", ".env", "exec", "-T", "db",
           "sh", "-c", 'psql -U "$POSTGRES_USER" -d pyeon -q -A -t']
    r = subprocess.run(cmd, input=sql.encode("utf-8"), cwd=ROOT, capture_output=True)
    print(r.stdout.decode("utf-8", "replace").strip())
    if r.returncode:
        sys.exit("적재 실패: " + r.stderr.decode("utf-8", "replace")[-400:])
    print("적재 완료")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔(cp949)에서 한글 외 문자(—) 출력 시 UnicodeEncodeError 방지
    sys.stderr.reconfigure(encoding="utf-8")
    main()
