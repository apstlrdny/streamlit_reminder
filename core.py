"""
core.py — Office Reminder System backend (no UI dependencies)
All networking, database, crypto, scheduling logic lives here.
Shared by both the Streamlit UI and the TCP server thread.
"""

import base64
import calendar
import hashlib
import hmac
import ipaddress
import json
import logging
import logging.handlers
import os
import socket
import sqlite3
import ssl
import sys
import threading
import time
from datetime import datetime, timedelta
from queue import Queue, Empty

# ── Paths ─────────────────────────────────────────────────────────────────────
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CERT_DIR       = os.path.join(BASE_DIR, "certs")
LOG_DIR        = os.path.join(BASE_DIR, "logs")
RECEIPT_DIR    = os.path.join(BASE_DIR, "receipts")
ATTACHMENT_DIR = os.path.join(BASE_DIR, "attachments")   # ← NEW
CONFIG_FILE    = os.path.join(BASE_DIR, "config.json")
DB_FILE        = os.path.join(BASE_DIR, "reminders.db")
CERT_FILE      = os.path.join(CERT_DIR, "server.crt")
KEY_FILE       = os.path.join(CERT_DIR, "server.key")

# ── Protocol ──────────────────────────────────────────────────────────────────
PROTOCOL_VER   = "2.0"
MSG_DELIMITER  = b"\x00END\x00"
MAX_MSG_BYTES  = 10 * 1024 * 1024
SOCKET_TIMEOUT = 30
SHARED_TOKEN   = "officereminder-secret-2025-xK9mPqRvTzLwNbYcDhFjEs"

# ── States ────────────────────────────────────────────────────────────────────
ST_PENDING  = "PENDING"
ST_SENDING  = "SENDING"
ST_SENT     = "SENT"
ST_FAILED   = "FAILED"
ST_AWAITING = "AWAITING_RECEIPT"
ST_VERIFIED = "VERIFIED"
ST_REJECTED = "REJECTED"
ST_COMPLETE = "COMPLETE"

RS_ACTIVE   = "ACTIVE"
RS_SNOOZED  = "SNOOZED"
RS_UPLOADED = "RECEIPT_UPLOADED"
RS_VERIFIED = "VERIFIED"
RS_REJECTED = "REJECTED"

RECURRENCE_OPTIONS = ["Once", "Hourly", "Daily", "Weekly", "Monthly", "Yearly"]
SNOOZE_OPTIONS     = [5, 15, 30]

_DEFAULTS = {
    "sender_id":          os.environ.get("COMPUTERNAME", socket.gethostname()),
    "default_target_ip":  "",
    "default_port":       5000,
    "recent_ips":         [],
    "scheduler_interval": 30,
    "retry_count":        3,
    "retry_delay":        5,
    "ssl_verify":         False,
    "listen_host":        "0.0.0.0",
    "listen_port":        5000,
    "certfile":           CERT_FILE,
    "keyfile":            KEY_FILE,
}

# ── Logging ───────────────────────────────────────────────────────────────────
def _make_logger(name: str) -> logging.Logger:
    os.makedirs(LOG_DIR, exist_ok=True)
    lg = logging.getLogger(name)
    lg.setLevel(logging.DEBUG)
    if lg.handlers:
        return lg
    fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s",
                             datefmt="%Y-%m-%d %H:%M:%S")
    fh = logging.handlers.RotatingFileHandler(
        os.path.join(LOG_DIR, f"{name}.log"),
        maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    ch = logging.StreamHandler()
    ch.setFormatter(fmt); ch.setLevel(logging.INFO)
    lg.addHandler(fh); lg.addHandler(ch)
    return lg

log = _make_logger("office_reminder")

# ── Config ────────────────────────────────────────────────────────────────────
def load_config() -> dict:
    cfg = dict(_DEFAULTS)
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception:
            pass
    cfg["shared_token"] = SHARED_TOKEN
    save_config(cfg)
    return cfg

def save_config(cfg: dict) -> None:
    os.makedirs(BASE_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in cfg.items() if k != "shared_token"}, f, indent=4)

# ── Crypto / packet ───────────────────────────────────────────────────────────
def make_token(payload: str, secret: str) -> str:
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()

def verify_token(payload: str, token: str, secret: str) -> bool:
    return hmac.compare_digest(make_token(payload, secret), token)

def valid_ip(ip: str) -> bool:
    try: ipaddress.IPv4Address(ip); return True
    except ValueError: return False

def valid_message(msg: str) -> tuple:
    if not msg or not msg.strip(): return False, "Message cannot be empty."
    if len(msg) > 500: return False, "Message exceeds 500 characters."
    return True, ""

def server_ssl_ctx(crt, key):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx

def client_ssl_ctx(cafile="", verify=False):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if verify and cafile and os.path.exists(cafile):
        ctx.load_verify_locations(cafile)
    else:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx

def build_packet(ptype: str, payload: dict, secret: str) -> bytes:
    payload["type"]      = ptype
    payload["version"]   = PROTOCOL_VER
    payload["timestamp"] = datetime.utcnow().isoformat()
    sign_str = f"{ptype}:{payload.get('message', '')}:{payload.get('reminder_id', '')}"
    payload["token"] = make_token(sign_str, secret)
    return json.dumps(payload).encode("utf-8") + MSG_DELIMITER

def parse_packet(raw: bytes) -> dict:
    raw = raw.replace(MSG_DELIMITER, b"").strip()
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as e:
        raise ValueError(f"Bad JSON: {e}")
    if "type" not in data:
        raise ValueError("Missing 'type' field")
    return data

def verify_packet(data: dict, secret: str) -> bool:
    sign_str = f"{data.get('type','')}:{data.get('message','')}:{data.get('reminder_id','')}"
    return verify_token(sign_str, data.get("token", ""), secret)

def recv_full(sock) -> bytes:
    buf = b""
    while True:
        chunk = sock.recv(8192)
        if not chunk:
            break
        buf += chunk
        if MSG_DELIMITER in buf:
            break
        if len(buf) > MAX_MSG_BYTES:
            raise ValueError("Packet too large.")
    return buf

# ── Recurrence ────────────────────────────────────────────────────────────────
def next_occurrence(base_dt: datetime, recurrence: str):
    r = recurrence.lower()
    if r == "once":    return None
    if r == "hourly":  return base_dt + timedelta(hours=1)
    if r == "daily":   return base_dt + timedelta(days=1)
    if r == "weekly":  return base_dt + timedelta(weeks=1)
    if r == "monthly":
        month = base_dt.month + 1
        year  = base_dt.year + (1 if month > 12 else 0)
        month = month if month <= 12 else 1
        day   = min(base_dt.day, calendar.monthrange(year, month)[1])
        return base_dt.replace(year=year, month=month, day=day)
    if r == "yearly":
        try:    return base_dt.replace(year=base_dt.year + 1)
        except: return base_dt.replace(year=base_dt.year + 1, day=28)
    return None

# ── Cert generation ───────────────────────────────────────────────────────────
def generate_cert(certfile, keyfile) -> tuple:
    os.makedirs(os.path.dirname(certfile), exist_ok=True)
    try:
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        import datetime as _dt

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, "OfficeReminder"),
        ])
        cert = (
            x509.CertificateBuilder()
            .subject_name(name).issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(_dt.datetime.utcnow())
            .not_valid_after(_dt.datetime.utcnow() + _dt.timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName([
                x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
            ]), critical=False)
            .sign(key, hashes.SHA256())
        )
        with open(certfile, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))
        with open(keyfile, "wb") as f:
            f.write(key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption()))
        return True, "Certificate generated."
    except ImportError:
        return False, "cryptography package not installed. Run: pip install cryptography"
    except Exception as e:
        return False, str(e)

# ── Database ──────────────────────────────────────────────────────────────────
class Database:
    def __init__(self, path: str = DB_FILE):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        os.makedirs(RECEIPT_DIR, exist_ok=True)
        os.makedirs(ATTACHMENT_DIR, exist_ok=True)   # ← NEW
        self._init()

    def _conn(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        return c

    def _init(self):
        with self._conn() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS sent_reminders (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                message          TEXT    NOT NULL,
                target_ip        TEXT    NOT NULL,
                port             INTEGER NOT NULL,
                scheduled_time   TEXT    NOT NULL,
                recurrence       TEXT    NOT NULL DEFAULT 'Once',
                status           TEXT    NOT NULL DEFAULT 'PENDING',
                retry_count      INTEGER NOT NULL DEFAULT 0,
                last_error       TEXT    DEFAULT '',
                created_at       TEXT    NOT NULL,
                sent_at          TEXT,
                receipt_path     TEXT,
                receipt_status   TEXT    DEFAULT '',
                occurrence_num   INTEGER DEFAULT 1,
                attachment_path  TEXT    DEFAULT '',
                attachment_name  TEXT    DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS ix_sent_status
              ON sent_reminders(status, scheduled_time);

            CREATE TABLE IF NOT EXISTS received_reminders (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                reminder_id      TEXT    NOT NULL,
                message          TEXT    NOT NULL,
                sender_ip        TEXT    NOT NULL,
                sender_port      INTEGER NOT NULL DEFAULT 5000,
                sender_id        TEXT    DEFAULT '',
                received_at      TEXT    NOT NULL,
                recurrence       TEXT    NOT NULL DEFAULT 'Once',
                snooze_until     TEXT,
                status           TEXT    NOT NULL DEFAULT 'ACTIVE',
                receipt_path     TEXT,
                reject_reason    TEXT    DEFAULT '',
                auth_status      TEXT    NOT NULL DEFAULT 'OK',
                occurrence_num   INTEGER DEFAULT 1,
                attachment_path  TEXT    DEFAULT '',
                attachment_name  TEXT    DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS ix_recv_status
              ON received_reminders(status);

            CREATE TABLE IF NOT EXISTS receipt_log (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                event_time      TEXT    NOT NULL,
                reminder_id     INTEGER NOT NULL,
                direction       TEXT    NOT NULL,
                event           TEXT    NOT NULL,
                filename        TEXT    DEFAULT '',
                file_path       TEXT    DEFAULT '',
                peer_ip         TEXT    DEFAULT '',
                peer_id         TEXT    DEFAULT '',
                message_preview TEXT    DEFAULT '',
                notes           TEXT    DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS ix_rlog_reminder ON receipt_log(reminder_id);
            CREATE INDEX IF NOT EXISTS ix_rlog_time     ON receipt_log(event_time DESC);
            """)
        self._migrate()

    def _migrate(self):
        with self._conn() as c:
            # received_reminders columns
            recv_cols = {r[1] for r in c.execute("PRAGMA table_info(received_reminders)")}
            if "reject_reason" not in recv_cols:
                c.execute("ALTER TABLE received_reminders ADD COLUMN reject_reason TEXT DEFAULT ''")
            if "sender_port" not in recv_cols:
                c.execute("ALTER TABLE received_reminders ADD COLUMN sender_port INTEGER DEFAULT 5000")
            if "attachment_path" not in recv_cols:
                c.execute("ALTER TABLE received_reminders ADD COLUMN attachment_path TEXT DEFAULT ''")
            if "attachment_name" not in recv_cols:
                c.execute("ALTER TABLE received_reminders ADD COLUMN attachment_name TEXT DEFAULT ''")
            # sent_reminders columns
            sent_cols = {r[1] for r in c.execute("PRAGMA table_info(sent_reminders)")}
            if "attachment_path" not in sent_cols:
                c.execute("ALTER TABLE sent_reminders ADD COLUMN attachment_path TEXT DEFAULT ''")
            if "attachment_name" not in sent_cols:
                c.execute("ALTER TABLE sent_reminders ADD COLUMN attachment_name TEXT DEFAULT ''")

    # ── Sent ──────────────────────────────────────────────────────────────────
    def add_sent(self, message, ip, port, scheduled: datetime,
                 recurrence="Once",
                 attachment_data: bytes = None,
                 attachment_name: str = "") -> int:
        """
        Insert a new sent reminder.  If attachment_data is provided it is saved
        to ATTACHMENT_DIR and the path is stored in the row.
        """
        att_path = ""
        if attachment_data and attachment_name:
            att_path = self._save_attachment_file(
                "sent", 0, attachment_data, attachment_name)  # id=0, will rename below
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO sent_reminders "
                "(message,target_ip,port,scheduled_time,recurrence,status,created_at,"
                " attachment_name) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (message, ip, port, scheduled.strftime("%Y-%m-%d %H:%M:%S"),
                 recurrence, ST_PENDING,
                 datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                 attachment_name))
            rid = cur.lastrowid
        # Rename with real id if we saved a temp file
        if attachment_data and attachment_name:
            proper_path = self._save_attachment_file(
                "sent", rid, attachment_data, attachment_name)
            # Remove the id=0 temp file if different
            if att_path and att_path != proper_path and os.path.exists(att_path):
                try: os.remove(att_path)
                except Exception: pass
            with self._conn() as c:
                c.execute("UPDATE sent_reminders SET attachment_path=? WHERE id=?",
                          (proper_path, rid))
        return rid

    def _save_attachment_file(self, prefix: str, rid: int,
                               data: bytes, filename: str) -> str:
        os.makedirs(ATTACHMENT_DIR, exist_ok=True)
        safe = f"{prefix}_{rid}_{filename}"
        path = os.path.join(ATTACHMENT_DIR, safe)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def get_due_sent(self) -> list:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._conn() as c:
            return c.execute(
                "SELECT * FROM sent_reminders WHERE status=? AND scheduled_time<=?"
                " ORDER BY scheduled_time", (ST_PENDING, now)).fetchall()

    def get_all_sent(self) -> list:
        with self._conn() as c:
            return c.execute(
                "SELECT * FROM sent_reminders ORDER BY created_at DESC LIMIT 300").fetchall()

    def get_sent(self, rid):
        with self._conn() as c:
            return c.execute("SELECT * FROM sent_reminders WHERE id=?", (rid,)).fetchone()

    def update_sent(self, rid, status, retries=0, error="") -> None:
        sent_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if status == ST_SENT else None
        with self._conn() as c:
            c.execute("UPDATE sent_reminders SET status=?,retry_count=?,last_error=?,sent_at=?"
                      " WHERE id=?", (status, retries, error, sent_at, rid))

    def update_sent_receipt(self, rid, receipt_status) -> None:
        with self._conn() as c:
            c.execute("UPDATE sent_reminders SET receipt_status=? WHERE id=?",
                      (receipt_status, rid))

    def save_receipt_to_sent(self, rid, file_data: bytes, filename: str) -> str:
        safe = f"sent_{rid}_{filename}"
        path = os.path.join(RECEIPT_DIR, safe)
        with open(path, "wb") as f:
            f.write(file_data)
        with self._conn() as c:
            c.execute("UPDATE sent_reminders SET receipt_path=?,receipt_status=? WHERE id=?",
                      (path, RS_UPLOADED, rid))
            row = c.execute("SELECT message, target_ip FROM sent_reminders WHERE id=?",
                            (rid,)).fetchone()
        self.log_receipt_event(rid, "SENT", "UPLOADED", filename=filename, file_path=path,
                               peer_ip=row["target_ip"] if row else "",
                               message_preview=row["message"][:80] if row else "")
        return path

    def schedule_next_occurrence(self, rid):
        with self._conn() as c:
            row = c.execute("SELECT * FROM sent_reminders WHERE id=?", (rid,)).fetchone()
        if not row or row["recurrence"] == "Once":
            return None
        base = datetime.strptime(row["scheduled_time"], "%Y-%m-%d %H:%M:%S")
        nxt  = next_occurrence(base, row["recurrence"])
        if nxt is None:
            return None
        occ = (row["occurrence_num"] or 1) + 1
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO sent_reminders (message,target_ip,port,scheduled_time,"
                "recurrence,status,created_at,occurrence_num,attachment_path,attachment_name)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (row["message"], row["target_ip"], row["port"],
                 nxt.strftime("%Y-%m-%d %H:%M:%S"), row["recurrence"],
                 ST_PENDING, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), occ,
                 row["attachment_path"] or "", row["attachment_name"] or ""))
            return cur.lastrowid

    def cancel_future_occurrences(self, rid) -> int:
        with self._conn() as c:
            row = c.execute("SELECT * FROM sent_reminders WHERE id=?", (rid,)).fetchone()
            if not row: return 0
            cur = c.execute(
                "UPDATE sent_reminders SET status='CANCELLED' WHERE status=? AND id!=?"
                " AND message=? AND target_ip=? AND recurrence=?",
                (ST_PENDING, rid, row["message"], row["target_ip"], row["recurrence"]))
            return cur.rowcount

    def delete_sent(self, rid) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM sent_reminders WHERE id=?", (rid,))

    # ── Received ──────────────────────────────────────────────────────────────
    def add_received(self, reminder_id, message, sender_ip, sender_id,
                     received_at, recurrence="Once", occ=1, sender_port=5000,
                     attachment_data: bytes = None,
                     attachment_name: str = "") -> int:
        att_path = ""
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO received_reminders "
                "(reminder_id,message,sender_ip,sender_port,"
                " sender_id,received_at,recurrence,status,occurrence_num,"
                " attachment_name) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (reminder_id, message, sender_ip, sender_port, sender_id,
                 received_at, recurrence, RS_ACTIVE, occ, attachment_name))
            rid = cur.lastrowid
        if attachment_data and attachment_name:
            att_path = self._save_attachment_file(
                "recv", rid, attachment_data, attachment_name)
            with self._conn() as c:
                c.execute(
                    "UPDATE received_reminders SET attachment_path=? WHERE id=?",
                    (att_path, rid))
        return rid

    def get_all_received(self) -> list:
        with self._conn() as c:
            return c.execute(
                "SELECT * FROM received_reminders ORDER BY received_at DESC LIMIT 300").fetchall()

    def get_received(self, rid):
        with self._conn() as c:
            return c.execute("SELECT * FROM received_reminders WHERE id=?", (rid,)).fetchone()

    def get_active_received(self) -> list:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._conn() as c:
            return c.execute(
                "SELECT * FROM received_reminders WHERE status=?"
                " OR (status=? AND (snooze_until IS NULL OR snooze_until<=?))",
                (RS_ACTIVE, RS_SNOOZED, now)).fetchall()

    def snooze_received(self, rid, minutes: int) -> None:
        until = (datetime.now() + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
        with self._conn() as c:
            c.execute("UPDATE received_reminders SET status=?,snooze_until=? WHERE id=?",
                      (RS_SNOOZED, until, rid))

    def update_received_status(self, rid, status) -> None:
        with self._conn() as c:
            c.execute("UPDATE received_reminders SET status=? WHERE id=?", (status, rid))

    def update_received_reject_reason(self, rid, reason: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE received_reminders SET reject_reason=? WHERE id=?", (reason, rid))

    def save_receipt_to_received(self, rid, file_data: bytes, filename: str) -> str:
        safe = f"recv_{rid}_{filename}"
        path = os.path.join(RECEIPT_DIR, safe)
        with open(path, "wb") as f:
            f.write(file_data)
        with self._conn() as c:
            c.execute("UPDATE received_reminders SET receipt_path=?,status=? WHERE id=?",
                      (path, RS_UPLOADED, rid))
            row = c.execute(
                "SELECT message, sender_ip, sender_id FROM received_reminders WHERE id=?",
                (rid,)).fetchone()
        self.log_receipt_event(rid, "RECEIVED", "UPLOADED", filename=filename, file_path=path,
                               peer_ip=row["sender_ip"] if row else "",
                               peer_id=row["sender_id"] if row else "",
                               message_preview=row["message"][:80] if row else "")
        return path

    def delete_received(self, rid) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM received_reminders WHERE id=?", (rid,))

    def clear_received(self) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM received_reminders")

    # ── Receipt log ───────────────────────────────────────────────────────────
    def log_receipt_event(self, reminder_id, direction, event, filename="",
                          file_path="", peer_ip="", peer_id="",
                          message_preview="", notes="") -> int:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO receipt_log (event_time,reminder_id,direction,event,filename,"
                "file_path,peer_ip,peer_id,message_preview,notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (ts, reminder_id, direction, event, filename, file_path,
                 peer_ip, peer_id, message_preview[:80], notes))
            return cur.lastrowid

    def get_receipt_log(self, reminder_id=None) -> list:
        with self._conn() as c:
            if reminder_id is not None:
                return c.execute(
                    "SELECT * FROM receipt_log WHERE reminder_id=?"
                    " ORDER BY event_time DESC", (reminder_id,)).fetchall()
            return c.execute(
                "SELECT * FROM receipt_log ORDER BY event_time DESC LIMIT 500").fetchall()

    def clear_receipt_log(self) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM receipt_log")


# ── Transport ─────────────────────────────────────────────────────────────────
class Transport:
    @staticmethod
    def connect(ip, port, cfg):
        ctx  = client_ssl_ctx(cfg.get("ca_cert", ""), cfg.get("ssl_verify", False))
        raw  = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw.settimeout(SOCKET_TIMEOUT)
        ssock = ctx.wrap_socket(raw, server_hostname=ip)
        ssock.connect((ip, int(port)))
        return ssock

    @staticmethod
    def transact(ip, port, cfg, ptype, payload) -> tuple:
        try:
            with Transport.connect(ip, port, cfg) as s:
                s.sendall(build_packet(ptype, payload, cfg["shared_token"]))
                resp = parse_packet(recv_full(s))
                return True, resp
        except ssl.SSLError as e:
            return False, {"error": f"SSL error: {e}"}
        except socket.timeout:
            return False, {"error": "Connection timed out."}
        except ConnectionRefusedError:
            return False, {"error": "Connection refused — is the other PC running?"}
        except OSError as e:
            return False, {"error": f"Network error: {e}"}
        except Exception as e:
            log.exception("Transport error")
            return False, {"error": str(e)}


# ── Scheduler ─────────────────────────────────────────────────────────────────
class Scheduler:
    def __init__(self, db: Database, cfg: dict, event_queue: Queue):
        self.db    = db
        self.cfg   = cfg
        self.queue = event_queue
        self._stop = threading.Event()
        self._t    = None

    def start(self):
        if self._t and self._t.is_alive(): return
        self._stop.clear()
        self._t = threading.Thread(target=self._loop, daemon=True, name="Scheduler")
        self._t.start()

    def stop(self):
        self._stop.set()
        if self._t: self._t.join(timeout=5)

    def _loop(self):
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception:
                log.exception("Scheduler error")
            self._stop.wait(self.cfg.get("scheduler_interval", 30))

    def _tick(self):
        for row in self.db.get_due_sent():
            threading.Thread(target=self._send_with_retry, args=(dict(row),),
                             daemon=True).start()

    def _send_with_retry(self, row):
        rid     = row["id"]
        message = row["message"]
        ip      = row["target_ip"]
        port    = row["port"]
        retries = self.cfg.get("retry_count", 3)
        delay   = self.cfg.get("retry_delay", 5)
        self.db.update_sent(rid, ST_SENDING)
        err = "unknown"

        # Load attachment if present
        att_data    = ""
        att_name    = row.get("attachment_name") or ""
        att_path    = row.get("attachment_path") or ""
        if att_path and os.path.exists(att_path) and att_name:
            try:
                with open(att_path, "rb") as f:
                    att_data = base64.b64encode(f.read()).decode("ascii")
            except Exception as e:
                log.warning("Could not read attachment for #%d: %s", rid, e)

        for attempt in range(1, retries + 1):
            ok, resp = Transport.transact(ip, port, self.cfg, "REMINDER", {
                "reminder_id":     str(rid),
                "message":         message,
                "sender_id":       self.cfg.get("sender_id", ""),
                "sender_port":     int(self.cfg.get("listen_port", 5000)),
                "recurrence":      row["recurrence"],
                "occurrence":      row.get("occurrence_num") or 1,
                "attachment_name": att_name,
                "attachment_data": att_data,
            })
            if ok and resp.get("type") == "ACK":
                self.db.update_sent(rid, ST_AWAITING, attempt)
                log.info("Reminder #%d delivered — awaiting receipt.", rid)
                self.queue.put({"type": "sent", "rid": rid})
                return
            err = resp.get("error", resp.get("type", "unknown"))
            log.warning("#%d attempt %d failed: %s", rid, attempt, err)
            if attempt < retries:
                time.sleep(delay)
        self.db.update_sent(rid, ST_FAILED, retries, err)
        self.queue.put({"type": "failed", "rid": rid, "error": err})

    def send_now(self, message, ip, port, reminder_id, recurrence="Once", occ=1,
                 attachment_data: bytes = None, attachment_name: str = "") -> tuple:
        att_encoded = ""
        if attachment_data and attachment_name:
            try:
                att_encoded = base64.b64encode(attachment_data).decode("ascii")
            except Exception:
                pass
        return Transport.transact(ip, port, self.cfg, "REMINDER", {
            "reminder_id":     str(reminder_id),
            "message":         message,
            "sender_id":       self.cfg.get("sender_id", ""),
            "sender_port":     int(self.cfg.get("listen_port", 5000)),
            "recurrence":      recurrence,
            "occurrence":      occ,
            "attachment_name": attachment_name or "",
            "attachment_data": att_encoded,
        })

    def send_verify(self, ip, port, reminder_id, accepted: bool, reason="") -> tuple:
        ptype = "VERIFY" if accepted else "REJECT"
        return Transport.transact(ip, port, self.cfg, ptype, {
            "reminder_id": str(reminder_id),
            "message":     reason,
        })


# ── TCP Server ────────────────────────────────────────────────────────────────
class TCPServer:
    def __init__(self, cfg, db: Database, event_queue: Queue):
        self.cfg   = cfg
        self.db    = db
        self.queue = event_queue
        self._run  = threading.Event()
        self._sock = None
        self._t    = None

    @property
    def running(self): return self._run.is_set()

    def start(self) -> tuple:
        if self.running: return False, "Already running."
        try:
            ctx = server_ssl_ctx(self.cfg["certfile"], self.cfg["keyfile"])
        except Exception as e:
            return False, f"SSL setup failed: {e}"
        try:
            raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            raw.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            raw.bind((self.cfg["listen_host"], int(self.cfg["listen_port"])))
            raw.listen(10)
            self._sock = ctx.wrap_socket(raw, server_side=True)
        except OSError as e:
            return False, f"Cannot bind port {self.cfg['listen_port']}: {e}"
        self._run.set()
        self._t = threading.Thread(target=self._accept, daemon=True, name="TCPServer")
        self._t.start()
        log.info("Server listening on port %d", self.cfg["listen_port"])
        return True, ""

    def stop(self):
        self._run.clear()
        try:
            if self._sock: self._sock.close()
        except Exception: pass
        if self._t: self._t.join(timeout=3)

    def _accept(self):
        while self._run.is_set():
            try:
                self._sock.settimeout(1.0)
                try:
                    cli, addr = self._sock.accept()
                except socket.timeout:
                    continue
                threading.Thread(target=self._handle,
                                 args=(cli, addr[0]), daemon=True).start()
            except OSError:
                break
            except Exception:
                log.exception("Accept error")

    def _handle(self, sock, sender_ip):
        try:
            sock.settimeout(SOCKET_TIMEOUT)
            data = parse_packet(recv_full(sock))
            if not verify_packet(data, self.cfg["shared_token"]):
                log.warning("Auth FAILED from %s", sender_ip)
                sock.sendall(build_packet("ERR", {"message": "AUTH_FAILED"},
                                          self.cfg["shared_token"]))
                return
            ptype = data.get("type")
            if   ptype == "REMINDER": self._on_reminder(sock, data, sender_ip)
            elif ptype == "RECEIPT":  self._on_receipt(sock, data, sender_ip)
            elif ptype in ("VERIFY", "REJECT"): self._on_verdict(sock, data, ptype)
            elif ptype == "PING":
                sock.sendall(build_packet("ACK", {"message": "pong"},
                                          self.cfg["shared_token"]))
            else:
                sock.sendall(build_packet("ERR", {"message": f"Unknown: {ptype}"},
                                          self.cfg["shared_token"]))
        except Exception:
            log.exception("Handle error from %s", sender_ip)
        finally:
            try: sock.close()
            except Exception: pass

    def _on_reminder(self, sock, data, sender_ip):
        message     = data.get("message", "")
        rid_remote  = data.get("reminder_id", "")
        sender_id   = data.get("sender_id", sender_ip)
        sender_port = int(data.get("sender_port", 5000))
        recurrence  = data.get("recurrence", "Once")
        occ         = data.get("occurrence", 1)

        # ── Attachment (optional) ─────────────────────────────────────────────
        att_name    = data.get("attachment_name", "") or ""
        att_encoded = data.get("attachment_data", "") or ""
        att_bytes   = None
        if att_name and att_encoded:
            try:
                att_bytes = base64.b64decode(att_encoded)
                log.info("Attachment received: %s (%d bytes)", att_name, len(att_bytes))
            except Exception as e:
                log.warning("Could not decode attachment from %s: %s", sender_ip, e)
                att_name  = ""
                att_bytes = None

        log.info("REMINDER from %s (id=%s, attachment=%s)", sender_ip, rid_remote, att_name or "none")
        ok, err = valid_message(message)
        if not ok:
            sock.sendall(build_packet("ERR", {"message": err}, self.cfg["shared_token"]))
            return
        received_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            local_id = self.db.add_received(
                rid_remote, message, sender_ip, sender_id,
                received_at, recurrence, occ,
                sender_port=sender_port,
                attachment_data=att_bytes,
                attachment_name=att_name,
            )
        except Exception as e:
            log.exception("DB add_received failed: %s", e)
            sock.sendall(build_packet("ERR", {"message": f"DB error: {e}"},
                                      self.cfg["shared_token"]))
            return
        sock.sendall(build_packet("ACK", {"reminder_id": rid_remote, "local_id": local_id},
                                   self.cfg["shared_token"]))
        log.info("REMINDER #%s → local #%d, ACK sent", rid_remote, local_id)
        self.queue.put({"type": "reminder", "local_id": local_id, "message": message,
                        "sender_ip": sender_ip, "sender_id": sender_id,
                        "received_at": received_at, "recurrence": recurrence,
                        "attachment_name": att_name})

    def _on_receipt(self, sock, data, sender_ip):
        rid_remote = data.get("reminder_id", "")
        filename   = data.get("filename", "file.bin")
        encoded    = data.get("filedata", "")
        log.info("RECEIPT from %s for reminder_id=%s", sender_ip, rid_remote)
        try:
            file_data = base64.b64decode(encoded)
            local_rid = int(rid_remote)
            path = self.db.save_receipt_to_sent(local_rid, file_data, filename)
            sock.sendall(build_packet("ACK", {"message": "Receipt saved"},
                                      self.cfg["shared_token"]))
            log.info("RECEIPT saved: #%d → %s", local_rid, path)
            self.queue.put({"type": "receipt", "rid": local_rid, "path": path,
                            "filename": filename})
        except Exception as e:
            log.exception("RECEIPT save error: %s", e)
            sock.sendall(build_packet("ERR", {"message": str(e)},
                                      self.cfg["shared_token"]))

    def _on_verdict(self, sock, data, ptype):
        rid_remote = data.get("reminder_id", "")
        reason     = data.get("message", "")
        with self.db._conn() as c:
            row = c.execute(
                "SELECT id FROM received_reminders WHERE reminder_id=?"
                " ORDER BY id DESC LIMIT 1", (rid_remote,)).fetchone()
        if row:
            new_status = RS_VERIFIED if ptype == "VERIFY" else RS_REJECTED
            self.db.update_received_status(row["id"], new_status)
            if ptype == "REJECT" and reason:
                self.db.update_received_reject_reason(row["id"], reason)
            log.info("Reminder %s → %s (reason: %s)", rid_remote, new_status, reason or "—")
            self.queue.put({"type": "verify" if ptype == "VERIFY" else "reject",
                            "local_id": row["id"], "reason": reason})
        sock.sendall(build_packet("ACK", {"message": "OK"}, self.cfg["shared_token"]))


# ── Receipt uploader ──────────────────────────────────────────────────────────
class ReceiptUploader:
    def __init__(self, cfg):
        self.cfg = cfg

    def upload(self, sender_ip, port, reminder_id, file_data: bytes, filename: str) -> tuple:
        if len(file_data) > 8 * 1024 * 1024:
            return False, {"error": "File too large (max 8 MB)."}
        encoded = base64.b64encode(file_data).decode("ascii")
        return Transport.transact(sender_ip, port, self.cfg, "RECEIPT", {
            "reminder_id": str(reminder_id),
            "filename":    filename,
            "filedata":    encoded,
            "message":     "",
        })


# ── App singleton (holds server + scheduler across Streamlit reruns) ──────────
class AppState:
    """
    One instance per Streamlit process, stored in st.session_state.
    Holds server, scheduler, DB, config, and the event queue.
    """
    _lock = threading.Lock()

    def __init__(self):
        self.cfg       = load_config()
        self.db        = Database()
        self.queue     = Queue()
        self.server    = TCPServer(self.cfg, self.db, self.queue)
        self.scheduler = Scheduler(self.db, self.cfg, self.queue)
        self._started  = False

    def ensure_started(self):
        with self._lock:
            if self._started:
                return
            crt = self.cfg.get("certfile", CERT_FILE)
            key = self.cfg.get("keyfile",  KEY_FILE)
            if not (os.path.exists(crt) and os.path.exists(key)):
                ok, msg = generate_cert(crt, key)
                if ok:
                    log.info("SSL cert auto-generated: %s", crt)
                else:
                    log.error("Cert generation failed: %s", msg)
            ok, err = self.server.start()
            if ok:
                log.info("TCP server started on port %d", self.cfg["listen_port"])
            else:
                log.error("Server start failed: %s", err)
            self.scheduler.start()
            self._started = True

    def drain_queue(self) -> list:
        events = []
        while True:
            try:
                events.append(self.queue.get_nowait())
            except Empty:
                break
        return events

    def get_my_ip(self) -> str:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"

    def reload_config(self):
        self.cfg = load_config()
        self.server.cfg    = self.cfg
        self.scheduler.cfg = self.cfg