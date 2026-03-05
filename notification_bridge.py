"""
notification_bridge.py — Lightweight HTTP API for the Service Worker
Runs on a separate port (default: 5001) alongside Streamlit.
Exposes:
  GET  /api/pending?after=<id>   → list of active received reminders
  POST /api/snooze               → { "id": N, "minutes": M }

Start it in a background thread from app.py or run standalone:
  python notification_bridge.py
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

import core
from core import Database, RS_ACTIVE, RS_SNOOZED

_db   = None
_port = 5001
_server_thread = None
_httpd = None


def _get_db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # silence access logs

    def _send_json(self, code: int, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/pending":
            self._send_json(404, {"error": "not found"})
            return

        params = parse_qs(parsed.query)
        try:
            after = int(params.get("after", ["0"])[0])
        except ValueError:
            after = 0

        db = _get_db()
        rows = db.get_active_received()
        result = []
        for r in rows:
            rid = r["id"]
            if rid <= after:
                continue
            result.append({
                "id":        rid,
                "message":   r["message"],
                "sender_id": r["sender_id"] or r["sender_ip"],
                "sender_ip": r["sender_ip"],
                "received_at": r["received_at"],
                "recurrence":  r["recurrence"],
                "status":      r["status"],
            })
        self._send_json(200, result)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/snooze":
            self._send_json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length", 0))
        body   = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(body)
            rid     = int(payload["id"])
            minutes = int(payload.get("minutes", 5))
        except Exception:
            self._send_json(400, {"error": "bad request"})
            return

        db = _get_db()
        db.snooze_received(rid, minutes)
        self._send_json(200, {"ok": True, "id": rid, "snoozed_minutes": minutes})


def start(port: int = 5001):
    """Start the bridge server in a daemon thread. Safe to call multiple times."""
    global _port, _httpd, _server_thread
    if _server_thread and _server_thread.is_alive():
        return  # already running

    _port = port

    def _run():
        global _httpd
        _httpd = HTTPServer(("127.0.0.1", port), _Handler)
        _httpd.serve_forever()

    _server_thread = threading.Thread(target=_run, daemon=True, name="NotifBridge")
    _server_thread.start()


def stop():
    global _httpd
    if _httpd:
        _httpd.shutdown()
        _httpd = None


if __name__ == "__main__":
    import time
    print("Starting notification bridge on port 5001…")
    start(5001)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop()