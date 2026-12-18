# 🏠 포켓몬 카드 배틀 60 — N40L 홈서버 + Tailscale 설치 가이드

`local` 브랜치는 N40L 홈서버에서 **게임 화면 + 계정/도감/코인 JSON 저장**을 함께 제공하기 위한 버전입니다.
- 저장 파일 위치: `./data/profiles.json` (일일 자동 백업: `./data/backups/profiles_YYYY-MM-DD.json`, 최근 14일 보관)
- 계정(프로필 ID) 단위 병합 저장을 지원하므로, 첫째(아이패드)와 둘째(갤럭시노트)가 동시에 플레이해도 데이터가 덮어씌워지지 않습니다.

---

## 1. N40L에 코드 받기 (`local` 브랜치)
```bash
git clone -b local https://github.com/woni100/pkm-game.git
cd pkm-game
```
(추후 업데이트 시: `git pull origin local`)

---

## 2. 서버 실행 (둘 중 편한 방법 선택)

### 방법 A. Docker로 실행 (⭐ 추천 — 재부팅 시 자동 실행)
```bash
docker compose up -d
```
- 상태 확인: `docker logs -f pkm-game-60`
- 중지: `docker compose down`

### 방법 B. Python 3로 부팅 시 자동 실행 등록 (Docker 없이 systemd 사용)
```bash
chmod +x scripts/install_systemd.sh
./scripts/install_systemd.sh
```
- N40L을 껐다 켤 때마다 자동으로 `server.py`가 실행됩니다 (`Restart=always`).
- 상태 확인: `sudo systemctl status pkm-game`
- 로그 확인: `journalctl -u pkm-game -f`
- (수동 일회성 실행만 원할 경우: `python3 server.py`)

---

## 3. Tailscale로 HTTPS 연결하기

### ① 내 Tailscale 기기들끼리만 접속 (보안 최고, 추천)
```bash
tailscale serve --bg 8090
```
- 발급된 `https://<N40L호스트명>.tailXXXX.ts.net` 주소로 아이패드·갤럭시노트·PC에서 접속하면 자동 연동됩니다!

### ② 아이들 기기에 Tailscale 앱 없이도 접속하고 싶을 때
```bash
tailscale funnel --bg 8090
```
- 일반 사파리/크롬에서도 `https://<N40L호스트명>.tailXXXX.ts.net` 주소로 바로 접속할 수 있습니다.

---

## 4. 동작 확인
- 접속 후 상단 헤더에 **`💾 N40L 연동됨`** 초록색 배지가 표시되면 정상 연결입니다!
- 집 Wi-Fi 내부 IP(`http://192.168.x.x:8090`)로 직접 접속해도 동일하게 동작합니다.
