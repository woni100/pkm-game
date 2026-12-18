#!/usr/bin/env python3
"""
포켓몬 카드 배틀 60 — N40L 홈서버용 초경량 정적 + 프로필 저장 서버
- 외부 패키지 설치 불필요 (Python 3 표준 라이브러리만 사용)
- 게임 파일(index.html, cards.json) 서빙 + 계정 단위 병합 저장 API(/api/profile)
- 원자적 파일 쓰기(tmp -> replace) + 일일 자동 백업(최근 14일 보관)
- CORS 지원 (N40L 직접 접속 및 GitHub Pages 연동 모두 가능)
"""

import json
import os
import shutil
import threading
import time
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("PKM_DATA_DIR", os.path.join(ROOT_DIR, "data"))
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
PROFILES_FILE = os.path.join(DATA_DIR, "profiles.json")
PORT = int(os.environ.get("PORT", "8090"))
HOST = os.environ.get("HOST", "0.0.0.0")

FILE_LOCK = threading.Lock()


def ensure_data_dirs():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(BACKUP_DIR, exist_ok=True)


def load_store() -> dict:
    ensure_data_dirs()
    if not os.path.exists(PROFILES_FILE):
        return {"version": 1, "profiles": {}, "updatedAt": 0}
    try:
        with open(PROFILES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("profiles"), dict):
                return data
    except Exception as e:
        print(f"[WARN] profiles.json 읽기 오류: {e}")
    return {"version": 1, "profiles": {}, "updatedAt": 0}


def write_store_atomic(data: dict):
    ensure_data_dirs()
    data["updatedAt"] = int(time.time() * 1000)
    tmp_path = PROFILES_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, PROFILES_FILE)

    # 하루 1회 자동 백업 (최근 14일 보관)
    today = datetime.now().strftime("%Y-%m-%d")
    backup_path = os.path.join(BACKUP_DIR, f"profiles_{today}.json")
    if not os.path.exists(backup_path):
        try:
            shutil.copy2(PROFILES_FILE, backup_path)
            backups = sorted(
                f for f in os.listdir(BACKUP_DIR)
                if f.startswith("profiles_") and f.endswith(".json")
            )
            for old_f in backups[:-14]:
                os.remove(os.path.join(BACKUP_DIR, old_f))
        except Exception as e:
            print(f"[WARN] 자동 백업 실패: {e}")


class PkmHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT_DIR, **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        if self.path.startswith("/api/") or self.path in ("/", "/index.html"):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def send_json(self, obj: dict, status: int = 200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 2 * 1024 * 1024:
                return None
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return None

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self.send_json({"ok": True, "server": "pkm-game-n40l", "time": int(time.time() * 1000)})
            return
        if parsed.path == "/api/profiles":
            with FILE_LOCK:
                store = load_store()
            self.send_json({"ok": True, "store": store})
            return
        # data/ 폴더 직접 다운로드 차단 (보안)
        if parsed.path.startswith("/data"):
            self.send_json({"ok": False, "error": "Forbidden"}, 403)
            return
        super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)

        # 계정(프로필 ID) 단위 병합 저장 — 동시 플레이 시 서로 덮어쓰지 않음!
        if parsed.path == "/api/profile":
            body = self.read_json_body()
            if not body or not isinstance(body.get("profile"), dict):
                self.send_json({"ok": False, "error": "Invalid profile payload"}, 400)
                return
            prof = body["profile"]
            pid = str(prof.get("id") or "").strip()
            if not pid or len(pid) > 64:
                self.send_json({"ok": False, "error": "Invalid profile id"}, 400)
                return
            with FILE_LOCK:
                store = load_store()
                prof["updatedAt"] = int(time.time() * 1000)
                store["profiles"][pid] = prof
                write_store_atomic(store)
            self.send_json({"ok": True, "id": pid, "updatedAt": prof["updatedAt"]})
            return

        # 전체 프로필 백업 복원/초기 일괄 병합
        if parsed.path == "/api/profiles/import":
            body = self.read_json_body()
            if not body or not isinstance(body.get("profiles"), dict):
                self.send_json({"ok": False, "error": "Invalid profiles payload"}, 400)
                return
            replace_all = bool(body.get("replace", False))
            with FILE_LOCK:
                store = load_store()
                if replace_all:
                    store["profiles"] = {}
                for pid, prof in body["profiles"].items():
                    if isinstance(prof, dict) and pid:
                        prof["updatedAt"] = int(time.time() * 1000)
                        store["profiles"][pid] = prof
                write_store_atomic(store)
            self.send_json({"ok": True, "count": len(store["profiles"])})
            return

        self.send_json({"ok": False, "error": "Not found"}, 404)

    def log_message(self, fmt, *args):
        # API 요청만 간결하게 로그 출력
        if self.path.startswith("/api/"):
            ts = datetime.now().strftime("%H:%M:%S")
            print(f"[{ts}] {self.address_string()} {fmt % args}")


def main():
    ensure_data_dirs()
    server = ThreadingHTTPServer((HOST, PORT), PkmHandler)
    print(f"🃏 포켓몬 카드 배틀 60 (N40L 서버) 실행 중!")
    print(f"   - 접속 주소: http://0.0.0.0:{PORT}")
    print(f"   - 데이터 폴더: {DATA_DIR}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n서버를 종료합니다.")
        server.server_close()


if __name__ == "__main__":
    main()
