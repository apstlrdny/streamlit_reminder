# Office Reminder System — Streamlit Web App

A complete rewrite of the desktop app as a Streamlit web application.  
Run it on each PC and access it from any browser on the same machine.

## Setup

```bash
pip install streamlit cryptography
```

## Run

```bash
streamlit run app.py
```

Then open **http://localhost:8501** in your browser.

## Files

| File | Purpose |
|---|---|
| `app.py` | Streamlit UI — all pages |
| `core.py` | Backend: DB, TCP server, scheduler, crypto |
| `requirements.txt` | Python dependencies |
| `.streamlit/config.toml` | Streamlit server config |

## How it works

- **Both PCs** run `streamlit run app.py`
- Each PC runs a TCP server on port 5000 (background thread, survives page reruns)
- Streamlit's `session_state` holds the singleton server/scheduler across reruns
- The page auto-refreshes every 15 seconds to pick up new events
- All data (DB, receipts, certs, logs) is saved next to `app.py`

## Pages

| Page | Description |
|---|---|
| 📤 Send | Compose and send/schedule reminders |
| 📥 Inbox | Received reminders — upload receipt, snooze |
| 📋 Outbox | Sent reminders — verify or reject receipts |
| 🗂 Receipt Log | Full audit trail of all receipt events |
| ⚙ Settings | Network, scheduler, cert management |
| 📜 Logs | Live application log viewer |

## Network requirements

- Both PCs on same LAN
- TCP port 5000 open in Windows Firewall on both machines
- Same `SHARED_TOKEN` in `core.py` on both PCs

INSTALL FIRST!
pip install streamlit cryptography python-docx openpyxl python-pptx


DELETE THESE!
certs/          ← SSL cert/key tied to this machine's IP
reminders.db    ← all your sent/received reminder data
receipts/       ← uploaded receipt files
attachments/    ← sent/received attachment files
logs/           ← application log files
config.json     ← has your machine's hostname, IP, port prefs

KEEP THESE!
app.py
core.py
notification_bridge.py
static/sw.js
requirements.txt (if you have one)