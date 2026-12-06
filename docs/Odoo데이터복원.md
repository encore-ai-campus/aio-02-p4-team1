## 팀원용 Odoo 데이터 복원

[편AI점 데이터 릴리스](https://github.com/munchkin112/PYEON-AI-JUMP/releases/tag/odoo-data-2026-12-03)의 Assets에서 `erpilot-convenience-demo-2026-12-03.zip`을 내려받아 이 저장소의 루트에 둡니다. Odoo 데이터베이스와 첨부 파일이 한 ZIP에 들어 있습니다. 이 스냅샷은 POS 판매 대상 720종, 공급처·단가·발주, 완료 POS 판매 줄 42,739건, 식품 610종의 모의 소비기한, 신선식품 로트 281개, 매입 청구서 초안 6건, POS 미연결 모의 행사 할인 36건을 포함합니다. 기존 POS 판매 시각은 보존됩니다. 풀지 않고 그대로 사용합니다. 이미 실행 중인 Odoo와 분리된 로컬 환경을 Docker Compose로 띄웁니다.

```powershell
git clone https://github.com/munchkin112/PYEON-AI-JUMP.git
cd PYEON-AI-JUMP
# 이 파일이 아직 없을 때만 .env를 생성합니다.
if (!(Test-Path .env)) {
  "ODOO_DB_PASSWORD=$([guid]::NewGuid().ToString('N'))" | Set-Content -Encoding utf8 .env
}
docker compose -p erpilot-team -f compose.restore.yaml up -d
docker compose -p erpilot-team -f compose.restore.yaml cp erpilot-convenience-demo-2026-12-03.zip web:/tmp/erpilot.zip
docker compose -p erpilot-team -f compose.restore.yaml exec -T web sh -c 'odoo db --db_host="$HOST" --db_user="$USER" --db_password="$PASSWORD" load --neutralize erpilot_demo /tmp/erpilot.zip'
```

복원 명령은 새 DB `erpilot_demo`를 생성합니다. 이미 같은 이름의 DB가 있으면 명령에서 다른 이름을 지정하세요. `--neutralize`는 복원본의 자동 실행과 외부 연동을 데모 환경에 맞게 비활성화하기 위한 옵션입니다.

공유본의 Odoo API 키와 외부 연동 자격 증명은 제거했고, 내부 사용자 비밀번호는 임시값 `1`로 초기화했습니다. 복원 후 아래 방법으로 점주 계정의 새 로컬 비밀번호를 지정하세요. 메일 전송·예약 작업은 중립화되어 있습니다.

```powershell
docker compose -p erpilot-team -f compose.restore.yaml exec web sh -c 'odoo shell -d erpilot_demo --db_host="$HOST" --db_user="$USER" --db_password="$PASSWORD" --no-http'
```

```python
from getpass import getpass
owner = env["res.users"].search([("login", "=", "store.manager@example.test")], limit=1)
owner.ensure_one()
password = getpass("New local Odoo password: ")
if len(password) >= 12:
    owner.write({"password": password})
    env.cr.commit()
else:
    print("Use at least 12 characters and try again.")

exit()
```

[복원된 Odoo에 로그인](http://localhost:8070/web/login?db=erpilot_demo)합니다. **재고 → 제품**, **구매 → 발주서**, **판매시점(POS) → 주문**에서 데이터를 확인할 수 있습니다. 대시보드는 로그인 후 [매장 운영 현황](http://localhost:8070/store/overview)에서 엽니다. 8070 포트가 사용 중이면 `.env`의 `ERPILOT_ODOO_PORT`에 다른 포트를 지정하고 주소도 바꿉니다.

n8n 워크플로와 자격 증명은 Odoo DB 밖에 있으므로 별도로 가져오고 설정합니다. n8n을 연결할 때는 DB 헤더를 `erpilot_demo`로 맞추고 로컬 API 키를 발급합니다.

입고 점검 데모는 n8n에서 JSON으로 가져올 수 있습니다. 데모는 요청 본문을 계산합니다. 연동 자격 증명은 각자 실행 환경에서 설정합니다.
