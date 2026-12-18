#!/usr/bin/env bash
# N40L(Linux) 부팅 시 포켓몬 카드 배틀 60 서버 자동 실행 등록 스크립트 (systemd)
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_USER="${SUDO_USER:-$(whoami)}"
PYTHON_BIN="$(command -v python3)"
SERVICE_NAME="pkm-game"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

if [ -z "$PYTHON_BIN" ]; then
  echo "❌ python3를 찾을 수 없습니다."
  exit 1
fi

echo "🛠️ systemd 서비스 생성 중: ${SERVICE_FILE}"
echo "   - 경로: ${APP_DIR}"
echo "   - 사용자: ${APP_USER}"
echo "   - Python: ${PYTHON_BIN}"

sudo tee "$SERVICE_FILE" > /dev/null <<EOF
[Unit]
Description=Pokemon TCG 60 Home Server (N40L)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${APP_USER}
WorkingDirectory=${APP_DIR}
Environment=PORT=8090
Environment=TZ=Asia/Seoul
ExecStart=${PYTHON_BIN} ${APP_DIR}/server.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now "${SERVICE_NAME}"

echo ""
echo "✅ 부팅 시 자동 실행 등록 및 서버 시작 완료!"
echo "   - 상태 확인: sudo systemctl status ${SERVICE_NAME}"
echo "   - 로그 확인: journalctl -u ${SERVICE_NAME} -f"
echo "   - 자동실행 해제: sudo systemctl disable --now ${SERVICE_NAME}"
