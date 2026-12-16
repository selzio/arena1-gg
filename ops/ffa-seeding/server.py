"""Local organizer interface; only public FFA ratings leave the browser's local session."""
import argparse
import json
import re
import threading
import subprocess
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
VALID_ID = re.compile(r"7656119[0-9]{10}\Z")

def qlstats(ids):
    target = "https://qlstats.net/elo/" + "+".join(ids)
    result = subprocess.run(
        ["curl", "--proto", "=https", "--fail", "--silent", "--show-error",
         "--connect-timeout", "4", "--max-time", "8", "--max-filesize", "500000",
         "--header", "Accept: application/json", target],
        check=True, capture_output=True, timeout=9,
    )
    raw = json.loads(result.stdout)
    info = raw.get("playerinfo", {})
    ratings = []
    for steam_id in ids:
        x = info.get(steam_id, {})
        if x.get("privacy") != "public" or x.get("allowRating") is not True or x.get("deactivated") is not False:
            continue
        ffa = x.get("ratings", {}).get("ffa", {})
        elo, games = ffa.get("elo"), ffa.get("games")
        if type(elo) not in (int, float) or type(games) is not int or games < 1 or not 0 <= elo < 10000:
            continue
        ratings.append({"id": steam_id, "elo": elo, "games": games})
    return ratings

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, payload, mime="application/json; charset=utf-8"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def host_ok(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.host_ok():
            return self.reply(403, {"error": "Только локальный доступ."})
        if self.path != "/":
            return self.reply(404, {"error": "Не найдено."})
        return self.reply(200, (HERE / "ARENA1-Draw.html").read_bytes(), "text/html; charset=utf-8")

    def do_POST(self):
        if not self.host_ok() or self.headers.get("Origin") != f"http://127.0.0.1:{self.server.server_port}":
            return self.reply(403, {"error": "Только локальный доступ."})
        if self.path != "/ratings" or self.headers.get_content_type() != "application/json":
            return self.reply(404, {"error": "Не найдено."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 2400:
                raise ValueError()
            data = json.loads(self.rfile.read(length))
            ids = data["ids"]
            if not isinstance(ids, list) or not 1 <= len(ids) <= 32:
                raise ValueError()
            if any(not isinstance(x,str) or not VALID_ID.fullmatch(x) for x in ids):
                raise ValueError()
            ids = list(dict.fromkeys(ids))
        except (ValueError, TypeError, KeyError):
            return self.reply(400, {"error": "Нужно от 1 до 32 корректных SteamID64."})
        try:
            return self.reply(200, {"ratings": qlstats(ids)})
        except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError):
            return self.reply(502, {"error": "QLStats не ответил. Можно продолжить с ручными рейтингами."})

    def log_message(self, *args):
        pass

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--no-open", action="store_true")
    args=p.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        url=f"http://127.0.0.1:{server.server_port}/"
        print(url, flush=True)
        if not args.no_open:
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nЗакрыто.", flush=True)

if __name__ == "__main__":
    main()
