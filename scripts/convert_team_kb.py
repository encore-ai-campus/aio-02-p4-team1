"""팀 저장소 규정집(PYEON-AI-JUMP/knowledge_base/*.md)을 kb_ingest_article 이 읽는 조항 형식으로 바꾼다.

- 입력: PYEON-AI-JUMP/knowledge_base/ 의 .md (README.md 제외). 팀 저장소 파일은 읽기만 한다
- 출력: 00.통합자료실/팀규정집/<doc_id>_<원래 파일명>.md — 팀 저장소에서 돌리면 n8n/kb/팀규정집/ (생성물 — 손으로 고치지 않는다. 팀 원본이 바뀌면 다시 돌린다)
- 변환: 팀 문서의 '## 제목' 절 하나 = 조항 하나 ('## 제N조 (제목)'). 본문 · 근거 링크는 글자 그대로 둔다
- 문서 ID 는 우리 운영규정(KB-ORD · KB-INV · KB-RCV · KB-APR · KB-ERP)과 겹치지 않게 따로 준다

사용: python scripts/convert_team_kb.py            (미리보기 — 문서 · 조항 수만 출력)
      python scripts/convert_team_kb.py --apply    (출력 폴더를 비우고 다시 쓴다)
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "PYEON-AI-JUMP" / "knowledge_base").is_dir():   # 기획 폴더(정본)에서 실행
    SRC = ROOT / "PYEON-AI-JUMP" / "knowledge_base"
    OUT = ROOT / "00.통합자료실" / "팀규정집"
else:                                                      # 팀 저장소(PYEON-AI-JUMP)에서 실행 — sync_to_team.py 가 보낸 위치
    SRC = ROOT / "knowledge_base"
    OUT = ROOT / "n8n" / "kb" / "팀규정집"

# 팀 파일(knowledge_base 기준 상대 경로) -> 문서 ID. 새 파일이 생기면 여기에 더한다 (없으면 멈춘다)
DOC_IDS = {
    "00_데이터_및_답변_원칙.md": "KB-PRI",
    "01_pos/결제_매뉴얼.md": "KB-PAY",
    "01_pos/영수증_재출력.md": "KB-RCP",
    "01_pos/정산_매뉴얼.md": "KB-CLS",
    "01_pos/환불_매뉴얼.md": "KB-RFD",
    "02_equipment/영수증_프린터_설명서.md": "KB-PRT",
    "02_equipment/장비_오류_대응.md": "KB-EQP",
    "03_inventory/발주관리.md": "KB-PUR",
    "03_inventory/소비기한_및_폐기.md": "KB-EXP",
    "03_inventory/입고검수.md": "KB-INS",
    "03_inventory/재고관리.md": "KB-CNT",
    "04_regulations/소비자분쟁해결기준.md": "KB-DSP",
    "04_regulations/청소년보호법.md": "KB-YTH",
    "05_store_operations/고객응대.md": "KB-CUS",
    "05_store_operations/교대근무_인수인계.md": "KB-SHF",
    "05_store_operations/택배업무.md": "KB-DLV",
}


def team_commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(SRC.parent), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def convert(rel: str, doc_id: str, version: str) -> tuple[str, int]:
    raw = (SRC / rel).read_text(encoding="utf-8").replace("\r\n", "\n")
    lines = raw.split("\n")
    title = next((l[2:].strip() for l in lines if l.startswith("# ")), Path(rel).stem)
    out = [f"# {title}", "",
           f"- 문서 ID: {doc_id}", f"- 버전: {version}", "- 시행일: 2026-12-03",
           f"- 원본: PYEON-AI-JUMP/knowledge_base/{rel}", "",
           "> 팀 저장소 규정집에서 scripts/convert_team_kb.py 로 변환한 생성물이다. 이 파일을 고치지 말고 팀 원본을 고친 뒤 다시 변환한다.", ""]
    n = 0
    for l in lines:
        if l.startswith("# "):
            continue
        m = re.match(r"^## (.+?)\s*$", l)
        if m:
            n += 1
            sec = m.group(1).replace("(", "[").replace(")", "]")  # 조항 머리글 정규식이 괄호로 제목을 자른다
            out.append(f"## 제{n}조 ({sec})")
        else:
            out.append(l)
    if n == 0:
        raise SystemExit(f"{rel}: '## ' 절이 없다")
    return "\n".join(out).rstrip() + "\n", n


def main() -> None:
    apply = "--apply" in sys.argv
    found = sorted(p.relative_to(SRC).as_posix() for p in SRC.rglob("*.md") if p.name != "README.md")
    unknown = [f for f in found if f not in DOC_IDS]
    missing = [f for f in DOC_IDS if f not in found]
    if unknown or missing:
        raise SystemExit(f"DOC_IDS 와 팀 파일이 다르다 — 새 파일: {unknown} · 사라진 파일: {missing}")
    version = f"team-{team_commit()}"
    results = []
    for rel in found:
        doc_id = DOC_IDS[rel]
        text, n = convert(rel, doc_id, version)
        results.append((doc_id, rel, n, text))
    total = sum(r[2] for r in results)
    for doc_id, rel, n, _ in results:
        print(f"{doc_id}  {n}조  {rel}")
    print(f"문서 {len(results)} · 조항 {total} · 버전 {version}")
    if not apply:
        print("미리보기다. 쓰려면 --apply")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for p in OUT.glob("*.md"):
        p.unlink()
    for doc_id, rel, _, text in results:
        (OUT / f"{doc_id}_{Path(rel).name}").write_text(text, encoding="utf-8")
    print(f"썼다: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔(cp949)에서 한글 외 문자(—) 출력 시 UnicodeEncodeError 방지
    sys.stderr.reconfigure(encoding="utf-8")
    main()
