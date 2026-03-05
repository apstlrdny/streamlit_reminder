"""
Office Reminder System — Streamlit Web UI
Run: streamlit run app.py
"""

import base64
import html as html_lib
import mimetypes
import os
from datetime import datetime, timedelta

import streamlit as st
import streamlit.components.v1 as _components

import core
from core import (
    AppState, Database, ReceiptUploader, Transport,
    RECURRENCE_OPTIONS, SNOOZE_OPTIONS,
    ST_AWAITING, ST_COMPLETE, ST_FAILED, ST_PENDING, ST_REJECTED, ST_VERIFIED,
    RS_ACTIVE, RS_REJECTED, RS_SNOOZED, RS_UPLOADED, RS_VERIFIED,
    LOG_DIR, RECEIPT_DIR, ATTACHMENT_DIR, DB_FILE,
    valid_ip, valid_message, save_config, generate_cert,
    CERT_FILE, KEY_FILE,
)
import notification_bridge

BRIDGE_PORT = 5001

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Office Reminder System",
    page_icon="📬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Syne:wght@400;600;700;800&display=swap');

:root {
  --bg:        #0f1117;
  --surface:   #1a1d27;
  --surface2:  #222636;
  --border:    #2e3250;
  --accent:    #5b8dee;
  --green:     #3ecf8e;
  --orange:    #f5a623;
  --red:       #e05c5c;
  --text:      #e2e6f0;
  --muted:     #6b7280;
  --mono:      'JetBrains Mono', monospace;
  --sans:      'Syne', sans-serif;
}
html, body, [class*="css"] {
  font-family: var(--sans);
  background-color: var(--bg);
  color: var(--text);
}
section[data-testid="stSidebar"] {
  background: var(--surface);
  border-right: 1px solid var(--border);
}
section[data-testid="stSidebar"] .stRadio label {
  font-family: var(--sans);
  font-weight: 600;
  font-size: 0.9rem;
  letter-spacing: 0.02em;
}
h1, h2, h3 { font-family: var(--sans); font-weight: 800; }
h1 { font-size: 1.8rem; letter-spacing: -0.03em; }
h2 { font-size: 1.2rem; color: var(--muted); font-weight: 600; }
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 1.2rem 1.4rem;
  margin-bottom: 0.75rem;
}
.card-tight {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 0.9rem 1.1rem;
  margin-bottom: 0.5rem;
}
.badge {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 99px;
  font-family: var(--mono);
  font-size: 0.72rem;
  font-weight: 600;
  letter-spacing: 0.04em;
}
.badge-green  { background: rgba(62,207,142,.15); color: #3ecf8e; border: 1px solid rgba(62,207,142,.3); }
.badge-orange { background: rgba(245,166,35,.15);  color: #f5a623; border: 1px solid rgba(245,166,35,.3); }
.badge-red    { background: rgba(224,92,92,.15);   color: #e05c5c; border: 1px solid rgba(224,92,92,.3); }
.badge-blue   { background: rgba(91,141,238,.15);  color: #5b8dee; border: 1px solid rgba(91,141,238,.3); }
.badge-grey   { background: rgba(107,114,128,.12); color: #6b7280; border: 1px solid rgba(107,114,128,.2); }
.server-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  background: var(--surface2);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 0.6rem 1rem;
  font-family: var(--mono);
  font-size: 0.82rem;
  margin-bottom: 1rem;
}
.dot-green { width:9px;height:9px;border-radius:50%;background:#3ecf8e;box-shadow:0 0 8px #3ecf8e88;display:inline-block; }
.dot-red   { width:9px;height:9px;border-radius:50%;background:#e05c5c;box-shadow:0 0 8px #e05c5c88;display:inline-block; }
.alert-info    { background:rgba(91,141,238,.1);  border:1px solid rgba(91,141,238,.3);  border-radius:8px; padding:.8rem 1rem; color:#9bb8f8; margin-bottom:.75rem; }
.alert-success { background:rgba(62,207,142,.1);  border:1px solid rgba(62,207,142,.3);  border-radius:8px; padding:.8rem 1rem; color:#6de0a8; margin-bottom:.75rem; }
.alert-warn    { background:rgba(245,166,35,.1);  border:1px solid rgba(245,166,35,.3);  border-radius:8px; padding:.8rem 1rem; color:#f5a623; margin-bottom:.75rem; }
.alert-danger  { background:rgba(224,92,92,.1);   border:1px solid rgba(224,92,92,.3);   border-radius:8px; padding:.8rem 1rem; color:#e05c5c; margin-bottom:.75rem; }
.mono { font-family: var(--mono); font-size: 0.8rem; }
.reason-box {
  background: rgba(224,92,92,.08);
  border-left: 3px solid #e05c5c;
  border-radius: 0 6px 6px 0;
  padding: .6rem .9rem;
  margin: .4rem 0;
  font-size: .88rem;
  color: #e8a0a0;
}
.stTextInput > div > div > input,
.stTextArea  > div > div > textarea,
.stSelectbox > div > div {
  background: var(--surface2) !important;
  border: 1px solid var(--border) !important;
  color: var(--text) !important;
  border-radius: 6px !important;
}
.stButton > button {
  font-family: var(--sans);
  font-weight: 700;
  border-radius: 6px;
  border: none;
  transition: opacity .15s;
}
.stButton > button:hover { opacity: .85; }
hr { border-color: var(--border) !important; margin: 1rem 0; }
.dataframe { font-family: var(--mono) !important; font-size: .78rem !important; }

/* ── Live dot ─────────────────────────────────────────────────────── */
@keyframes pulse {
  0%,100% { opacity: 1; }
  50%      { opacity: 0.35; }
}
.live-dot {
  display: inline-block;
  width: 7px; height: 7px;
  border-radius: 50%;
  background: #3ecf8e;
  box-shadow: 0 0 6px #3ecf8e99;
  animation: pulse 2s infinite;
  margin-right: 5px;
  vertical-align: middle;
}
.live-label {
  font-family: var(--mono);
  font-size: 0.72rem;
  color: #3ecf8e;
  letter-spacing: 0.05em;
  vertical-align: middle;
}

/* ── Popup overlay ────────────────────────────────────────────────── */
#ors-overlay {
  display: none;
  position: fixed;
  inset: 0;
  z-index: 99999;
  background: rgba(10, 11, 18, 0.82);
  backdrop-filter: blur(6px);
  -webkit-backdrop-filter: blur(6px);
  align-items: center;
  justify-content: center;
}
#ors-overlay.visible { display: flex; }

@keyframes fadeIn  { from { opacity:0; } to { opacity:1; } }
@keyframes slideUp {
  from { transform: translateY(40px) scale(.95); opacity: 0; }
  to   { transform: translateY(0)    scale(1);   opacity: 1; }
}
@keyframes ringPulse {
  0%   { box-shadow: 0 0 0 0   rgba(245,166,35,.7); }
  70%  { box-shadow: 0 0 0 18px rgba(245,166,35,0);  }
  100% { box-shadow: 0 0 0 0   rgba(245,166,35,0);   }
}

#ors-popup {
  background: #1a1d27;
  border: 1px solid #f5a62355;
  border-radius: 16px;
  padding: 2rem 2.2rem 1.6rem;
  max-width: 480px;
  width: 92vw;
  box-shadow: 0 32px 80px rgba(0,0,0,.6), 0 0 0 1px #2e3250;
  animation: slideUp .35s cubic-bezier(.16,1,.3,1);
  position: relative;
}
.ors-bell {
  font-size: 1.8rem;
  display: block;
  text-align: center;
  width: 56px; height: 56px;
  line-height: 56px;
  margin: 0 auto .8rem;
  background: rgba(245,166,35,.1);
  border: 1px solid rgba(245,166,35,.3);
  border-radius: 50%;
  animation: ringPulse 1.4s infinite;
}
.ors-from {
  font-family: 'JetBrains Mono', monospace;
  font-size: .72rem;
  color: #f5a623;
  letter-spacing: .08em;
  text-align: center;
  margin-bottom: .25rem;
  text-transform: uppercase;
}
.ors-title {
  font-family: 'Syne', sans-serif;
  font-size: 1.1rem;
  font-weight: 800;
  color: #e2e6f0;
  text-align: center;
  margin-bottom: .2rem;
}
.ors-recur {
  font-family: 'JetBrains Mono', monospace;
  font-size: .68rem;
  color: #6b7280;
  text-align: center;
  margin-bottom: 1rem;
}
.ors-message {
  background: #222636;
  border: 1px solid #2e3250;
  border-radius: 8px;
  padding: .8rem 1rem;
  font-size: .93rem;
  color: #c9d1e0;
  line-height: 1.55;
  margin-bottom: 1.2rem;
  max-height: 130px;
  overflow-y: auto;
  word-break: break-word;
}
.ors-actions {
  display: flex;
  gap: .6rem;
  justify-content: center;
  margin-bottom: .85rem;
  flex-wrap: wrap;
}
.ors-btn {
  font-family: 'Syne', sans-serif;
  font-weight: 700;
  font-size: .82rem;
  border: none;
  border-radius: 7px;
  padding: .52rem 1.1rem;
  cursor: pointer;
  transition: opacity .15s, transform .1s;
}
.ors-btn:hover  { opacity:.85; transform:translateY(-1px); }
.ors-btn:active { transform:translateY(0); }
.ors-btn-primary { background:#5b8dee; color:#fff; }
.ors-btn-snooze  { background:#2e3250; color:#a0aec0; border:1px solid #3a3f60; }
.ors-btn-snooze:hover { background:#3a3f60; color:#e2e6f0; }
.ors-snooze-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: .5rem;
  flex-wrap: wrap;
}
.ors-snooze-label {
  font-family: 'JetBrains Mono', monospace;
  font-size: .68rem;
  color: #6b7280;
  letter-spacing: .05em;
}
.ors-close {
  position: absolute;
  top: .75rem; right: .85rem;
  background: none;
  border: none;
  color: #6b7280;
  font-size: 1rem;
  cursor: pointer;
  padding: .2rem .4rem;
  border-radius: 4px;
  transition: color .15s;
}
.ors-close:hover { color: #e2e6f0; }
.ors-queue-badge {
  position: absolute;
  top: .72rem; left: .85rem;
  font-family: 'JetBrains Mono', monospace;
  font-size: .62rem;
  color: #f5a623;
  background: rgba(245,166,35,.12);
  border: 1px solid rgba(245,166,35,.25);
  border-radius: 99px;
  padding: 2px 7px;
}
</style>
""", unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════════════
#  SESSION STATE BOOTSTRAP
# ═════════════════════════════════════════════════════════════════════════════

def get_app() -> AppState:
    if "app" not in st.session_state:
        st.session_state.app = AppState()
        st.session_state.app.ensure_started()
        st.session_state.notifications = []
        notification_bridge.start(BRIDGE_PORT)
        start_lan_scan_background()          # ← ADD THIS LINE
    app: AppState = st.session_state.app
    for ev in app.drain_queue():
        st.session_state.notifications.append(ev)
    return app

def get_notifications():
    return st.session_state.get("notifications", [])

def clear_notifications():
    st.session_state.notifications = []


# ═════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ═════════════════════════════════════════════════════════════════════════════

STATUS_BADGE = {
    "PENDING":          ("⏳", "badge-grey"),
    "SENDING":          ("📡", "badge-blue"),
    "SENT":             ("✉️", "badge-blue"),
    "AWAITING_RECEIPT": ("⌛", "badge-orange"),
    "VERIFIED":         ("✅", "badge-green"),
    "COMPLETE":         ("✅", "badge-green"),
    "REJECTED":         ("❌", "badge-red"),
    "FAILED":           ("💥", "badge-red"),
    "CANCELLED":        ("🚫", "badge-grey"),
    "ACTIVE":           ("🔔", "badge-orange"),
    "SNOOZED":          ("💤", "badge-blue"),
    "RECEIPT_UPLOADED": ("📎", "badge-blue"),
}

def status_badge(status: str) -> str:
    icon, cls = STATUS_BADGE.get(status, ("•", "badge-grey"))
    return f'<span class="badge {cls}">{icon} {status}</span>'

def file_preview_html(path: str) -> str:
    """Legacy: inline HTML for images only (used in Inbox/Outbox)."""
    if not path or not os.path.exists(path):
        return None
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"):
        with open(path, "rb") as f:
            data = f.read()
        mime = mimetypes.guess_type(path)[0] or "image/png"
        b64  = base64.b64encode(data).decode()
        return f'<img src="data:{mime};base64,{b64}" style="max-width:100%;max-height:400px;border-radius:8px;border:1px solid var(--border)"/>'
    return None

def receipt_download_button(path: str, label="⬇ Download Receipt", key=None):
    if not path or not os.path.exists(path):
        return
    with open(path, "rb") as f:
        data = f.read()
    st.download_button(label, data=data, file_name=os.path.basename(path),
                       use_container_width=True, key=key)


# ═════════════════════════════════════════════════════════════════════════════
#  DOCUMENT PREVIEW  (Receipt Log — PDF / DOCX / XLSX / PPTX / images)
# ═════════════════════════════════════════════════════════════════════════════

def render_document_preview(path: str, key_prefix: str = ""):
    """
    Rich inline document viewer used in the Receipt Log.

    Supported formats
    ─────────────────
    • Images (.jpg .jpeg .png .gif .bmp .webp) → <img> tag
    • PDF    (.pdf)                            → embedded iframe (base64 data URI)
    • Word   (.docx)                           → paragraphs + tables → HTML
    • Excel  (.xlsx / .xls)                   → sheet tables → HTML (max 50 rows × 3 sheets)
    • PowerPoint (.pptx)                       → slide text cards (max 20 slides)
    • Other formats                            → download button only
    """
    if not path or not os.path.exists(path):
        return

    ext   = os.path.splitext(path)[1].lower()
    fname = os.path.basename(path)

    # ── Toolbar shared style strings ──────────────────────────────────
    WRAP_OPEN = (
        '<div style="background:var(--surface2);border:1px solid var(--border);'
        'border-radius:10px;overflow:hidden;margin:.6rem 0;">'
    )
    def toolbar(icon, label):
        return (
            f'<div style="background:var(--surface);padding:.45rem .9rem;'
            f'font-family:var(--mono);font-size:.72rem;color:var(--muted);'
            f'border-bottom:1px solid var(--border);letter-spacing:.04em;">'
            f'{icon} {label} — {html_lib.escape(fname)}</div>'
        )
    WRAP_CLOSE = '</div>'

    # ── Image ──────────────────────────────────────────────────────────
    if ext in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"):
        with open(path, "rb") as f:
            data = f.read()
        mime = mimetypes.guess_type(path)[0] or "image/png"
        b64  = base64.b64encode(data).decode()
        st.markdown(
            f'{WRAP_OPEN}{toolbar("🖼", "IMAGE PREVIEW")}'
            f'<div style="padding:.75rem;">'
            f'<img src="data:{mime};base64,{b64}" '
            f'style="max-width:100%;max-height:500px;border-radius:6px;display:block;margin:auto;"/>'
            f'</div>{WRAP_CLOSE}',
            unsafe_allow_html=True,
        )
        return

    # ── PDF ────────────────────────────────────────────────────────────
    if ext == ".pdf":
        with open(path, "rb") as f:
            pdf_bytes = f.read()
        b64 = base64.b64encode(pdf_bytes).decode()
        st.markdown(
            f'{WRAP_OPEN}{toolbar("📄", "PDF PREVIEW")}'
            f'<iframe src="data:application/pdf;base64,{b64}" '
            f'width="100%" height="620" '
            f'style="border:none;display:block;background:#fff;">'
            f'</iframe>{WRAP_CLOSE}',
            unsafe_allow_html=True,
        )
        return

    # ── DOCX ───────────────────────────────────────────────────────────
    if ext == ".docx":
        try:
            from docx import Document

            doc = Document(path)
            parts = [
                WRAP_OPEN, toolbar("📝", "WORD DOCUMENT PREVIEW"),
                '<div style="padding:1.2rem 1.5rem;max-height:560px;overflow-y:auto;'
                'font-family:Georgia,serif;font-size:.92rem;line-height:1.7;color:var(--text);">',
            ]

            def _runs_html(para):
                out = []
                for run in para.runs:
                    t = html_lib.escape(run.text)
                    if run.bold and run.italic: t = f"<b><i>{t}</i></b>"
                    elif run.bold:              t = f"<b>{t}</b>"
                    elif run.italic:            t = f"<i>{t}</i>"
                    elif run.underline:         t = f"<u>{t}</u>"
                    out.append(t)
                return "".join(out) or html_lib.escape(para.text)

            for para in doc.paragraphs:
                style = para.style.name if para.style else ""
                text  = para.text.strip()
                if not text:
                    parts.append('<div style="height:.5rem;"></div>')
                    continue
                if "Heading 1" in style:
                    parts.append(f'<h2 style="font-family:var(--sans);font-size:1.15rem;'
                                  f'font-weight:800;margin:.9rem 0 .3rem;color:var(--text);">'
                                  f'{html_lib.escape(text)}</h2>')
                elif "Heading 2" in style:
                    parts.append(f'<h3 style="font-family:var(--sans);font-size:1rem;'
                                  f'font-weight:700;margin:.7rem 0 .2rem;color:var(--text);">'
                                  f'{html_lib.escape(text)}</h3>')
                elif "Heading" in style:
                    parts.append(f'<h4 style="font-family:var(--sans);font-size:.9rem;'
                                  f'font-weight:700;margin:.5rem 0 .15rem;">'
                                  f'{html_lib.escape(text)}</h4>')
                elif "List" in style:
                    parts.append(f'<div style="padding-left:1.4rem;margin:.15rem 0;">'
                                  f'• {_runs_html(para)}</div>')
                else:
                    parts.append(f'<p style="margin:.25rem 0;">{_runs_html(para)}</p>')

            for table in doc.tables:
                parts.append(
                    '<table style="border-collapse:collapse;width:100%;margin:.9rem 0;'
                    'font-size:.83rem;font-family:var(--sans);">')
                for i, row in enumerate(table.rows):
                    parts.append("<tr>")
                    for cell in row.cells:
                        tag = "th" if i == 0 else "td"
                        bg  = "background:var(--surface2);font-weight:700;" if i == 0 else (
                              "background:rgba(255,255,255,.015);" if i % 2 == 0 else "")
                        parts.append(
                            f'<{tag} style="border:1px solid var(--border);'
                            f'padding:.35rem .65rem;{bg}">'
                            f'{html_lib.escape(cell.text)}</{tag}>')
                    parts.append("</tr>")
                parts.append("</table>")

            parts += ['</div>', WRAP_CLOSE]
            st.markdown("".join(parts), unsafe_allow_html=True)
        except Exception as e:
            st.warning(f"⚠ Could not render DOCX preview: {e}")
        return

    # ── XLSX ───────────────────────────────────────────────────────────
    if ext in (".xlsx", ".xls"):
        try:
            import openpyxl

            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            parts = [
                WRAP_OPEN, toolbar("📊", "EXCEL SPREADSHEET PREVIEW"),
                '<div style="padding:1rem;max-height:560px;overflow:auto;">',
            ]
            for sheet_name in wb.sheetnames[:3]:
                ws = wb[sheet_name]
                parts.append(
                    f'<div style="font-family:var(--mono);font-size:.7rem;'
                    f'color:var(--muted);margin:.5rem 0 .3rem;letter-spacing:.04em;">'
                    f'SHEET: {html_lib.escape(sheet_name)}</div>')
                parts.append(
                    '<div style="overflow-x:auto;margin-bottom:1.2rem;">'
                    '<table style="border-collapse:collapse;font-size:.79rem;'
                    'font-family:var(--mono);white-space:nowrap;">')
                rows = list(ws.iter_rows(max_row=50, values_only=True))
                for i, row in enumerate(rows):
                    parts.append("<tr>")
                    for cell in row:
                        val = html_lib.escape(str(cell)) if cell is not None else ""
                        tag = "th" if i == 0 else "td"
                        bg  = ("background:var(--surface);font-weight:700;"
                               if i == 0
                               else "background:rgba(255,255,255,.018);" if i % 2 == 0 else "")
                        parts.append(
                            f'<{tag} style="border:1px solid var(--border);'
                            f'padding:.3rem .6rem;{bg}">{val}</{tag}>')
                    parts.append("</tr>")
                if ws.max_row and ws.max_row > 50:
                    parts.append(
                        f'<tr><td colspan="999" style="padding:.4rem .6rem;'
                        f'color:var(--muted);font-style:italic;text-align:center;">'
                        f'… {ws.max_row - 50} more row(s) not shown</td></tr>')
                parts.append('</table></div>')
            parts += ['</div>', WRAP_CLOSE]
            st.markdown("".join(parts), unsafe_allow_html=True)
        except Exception as e:
            st.warning(f"⚠ Could not render XLSX preview: {e}")
        return

    # ── PPTX ───────────────────────────────────────────────────────────
    if ext == ".pptx":
        try:
            from pptx import Presentation

            prs   = Presentation(path)
            total = len(prs.slides)
            parts = [
                WRAP_OPEN,
                toolbar("📑", f"POWERPOINT PREVIEW  ({total} slide{'s' if total != 1 else ''})"),
                '<div style="padding:1rem;max-height:560px;overflow-y:auto;'
                'display:flex;flex-direction:column;gap:.65rem;">',
            ]
            for idx, slide in enumerate(prs.slides[:20], 1):
                texts = []
                title_text = ""
                for shape in slide.shapes:
                    if not shape.has_text_frame:
                        continue
                    for pi, para in enumerate(shape.text_frame.paragraphs):
                        t = para.text.strip()
                        if not t:
                            continue
                        # Treat first non-empty paragraph of first shape as slide title
                        if not title_text and pi == 0:
                            title_text = html_lib.escape(t)
                        else:
                            texts.append(html_lib.escape(t))

                title_html = (
                    f'<div style="font-family:var(--sans);font-weight:800;'
                    f'font-size:.95rem;color:var(--text);margin-bottom:.4rem;">'
                    f'{title_text}</div>'
                ) if title_text else ""

                body_html = (
                    f'<div style="font-size:.85rem;line-height:1.55;color:#c9d1e0;">'
                    f'{"<br/>".join(texts)}</div>'
                ) if texts else (
                    '<div style="font-style:italic;color:var(--muted);font-size:.8rem;">'
                    '— empty slide —</div>'
                )

                parts.append(
                    f'<div style="background:var(--surface);border:1px solid var(--border);'
                    f'border-radius:8px;padding:.75rem 1rem;">'
                    f'<div style="font-family:var(--mono);font-size:.65rem;color:var(--muted);'
                    f'letter-spacing:.05em;margin-bottom:.35rem;">SLIDE {idx} / {total}</div>'
                    f'{title_html}{body_html}</div>')

            if total > 20:
                parts.append(
                    f'<div style="text-align:center;color:var(--muted);'
                    f'font-family:var(--mono);font-size:.7rem;padding:.4rem;">'
                    f'… {total - 20} more slide(s) not shown</div>')
            parts += ['</div>', WRAP_CLOSE]
            st.markdown("".join(parts), unsafe_allow_html=True)
        except Exception as e:
            st.warning(f"⚠ Could not render PPTX preview: {e}")
        return

    # ── Unsupported — show badge ───────────────────────────────────────
    st.markdown(
        f'<div class="alert-info" style="display:inline-flex;gap:.5rem;align-items:center;">'
        f'📎 <b>{html_lib.escape(fname)}</b> — no inline preview available for <code>{ext}</code></div>',
        unsafe_allow_html=True,
    )


# ═════════════════════════════════════════════════════════════════════════════
#  POPUP OVERLAY + SERVICE WORKER
# ═════════════════════════════════════════════════════════════════════════════

@st.fragment
def inject_reminder_system(app: AppState):
    """
    Injects the full notification system as a single self-contained
    components.html iframe that:
    - Renders a fixed full-screen overlay modal (visible above Streamlit)
    - Polls the bridge every 5s for pending reminders
    - Plays a chime on new reminders
    - Supports snooze + dismiss + Open Inbox navigation
    - Hands off to Service Worker when tab is hidden
    """
    sw_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "sw.js")
    try:
        with open(sw_path, "r", encoding="utf-8") as f:
            sw_source = f.read()
    except FileNotFoundError:
        sw_source = "self.addEventListener('install',()=>self.skipWaiting());"

    sw_escaped = (sw_source
                  .replace("\\", "\\\\")
                  .replace("`", "\\`")
                  .replace("${", "\\${"))

    _components.html(f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ background:transparent; overflow:hidden; }}

  @keyframes fadeIn  {{ from{{opacity:0}} to{{opacity:1}} }}
  @keyframes slideDown {{
    from {{ transform:translateY(-60px) scale(.96); opacity:0; }}
    to   {{ transform:translateY(0)     scale(1);   opacity:1; }}
  }}
  @keyframes ringPulse {{
    0%   {{ box-shadow:0 0 0 0   rgba(245,166,35,.8); }}
    70%  {{ box-shadow:0 0 0 18px rgba(245,166,35,0);  }}
    100% {{ box-shadow:0 0 0 0   rgba(245,166,35,0);   }}
  }}

  /* Full-screen backdrop rendered inside the iframe,
     but the iframe itself is position:fixed in the parent via JS */
  #backdrop {{
    display:none;
    position:fixed; inset:0; z-index:2147483647;
    background:rgba(10,11,18,.75);
    backdrop-filter:blur(6px);
    -webkit-backdrop-filter:blur(6px);
    align-items:flex-start;
    justify-content:center;
    padding-top:3.5vh;
    animation:fadeIn .2s ease;
  }}
  #backdrop.visible {{ display:flex; }}

  #popup {{
    background:#1a1d27;
    border:1px solid #f5a62355;
    border-radius:16px;
    padding:1.6rem 2rem 1.4rem;
    width:min(480px,92vw);
    box-shadow:0 32px 80px rgba(0,0,0,.7), 0 0 0 1px #2e3250;
    animation:slideDown .35s cubic-bezier(.16,1,.3,1);
    position:relative;
    font-family:'Segoe UI',system-ui,sans-serif;
  }}
  .bell {{
    font-size:1.7rem; width:52px; height:52px; line-height:52px;
    text-align:center; border-radius:50%;
    background:rgba(245,166,35,.1); border:1px solid rgba(245,166,35,.3);
    margin:0 auto .75rem; display:block;
    animation:ringPulse 1.4s infinite;
  }}
  .from {{
    font-family:'Courier New',monospace; font-size:.7rem; color:#f5a623;
    letter-spacing:.08em; text-align:center; margin-bottom:.2rem;
    text-transform:uppercase;
  }}
  .title {{
    font-size:1.05rem; font-weight:800; color:#e2e6f0;
    text-align:center; margin-bottom:.15rem;
  }}
  .recur {{
    font-family:'Courier New',monospace; font-size:.67rem; color:#6b7280;
    text-align:center; margin-bottom:.9rem;
  }}
  .msg {{
    background:#222636; border:1px solid #2e3250; border-radius:8px;
    padding:.75rem 1rem; font-size:.9rem; color:#c9d1e0; line-height:1.55;
    margin-bottom:1.1rem; max-height:120px; overflow-y:auto;
    word-break:break-word;
  }}
  .actions {{ display:flex; gap:.5rem; justify-content:center; margin-bottom:.8rem; flex-wrap:wrap; }}
  .btn {{
    font-weight:700; font-size:.8rem; border:none; border-radius:7px;
    padding:.48rem 1rem; cursor:pointer;
    transition:opacity .15s, transform .1s;
  }}
  .btn:hover  {{ opacity:.85; transform:translateY(-1px); }}
  .btn:active {{ transform:translateY(0); }}
  .btn-primary {{ background:#5b8dee; color:#fff; }}
  .btn-snooze  {{ background:#2e3250; color:#a0aec0; border:1px solid #3a3f60; }}
  .btn-snooze:hover {{ background:#3a3f60; color:#e2e6f0; }}
  .snooze-row {{ display:flex; align-items:center; justify-content:center; gap:.45rem; flex-wrap:wrap; }}
  .snooze-lbl {{ font-family:'Courier New',monospace; font-size:.67rem; color:#6b7280; letter-spacing:.05em; }}
  .qbadge {{
    position:absolute; top:.68rem; left:.8rem;
    font-family:'Courier New',monospace; font-size:.6rem; color:#f5a623;
    background:rgba(245,166,35,.12); border:1px solid rgba(245,166,35,.25);
    border-radius:99px; padding:2px 7px;
  }}

  /* Toast */
  #toast {{
    display:none; position:fixed; bottom:1.5rem; left:50%;
    transform:translateX(-50%);
    background:#1a1d27; border:1px solid #2e3250; border-radius:8px;
    padding:.55rem 1.1rem; color:#e2e6f0; font-weight:700; font-size:.85rem;
    z-index:2147483647; box-shadow:0 8px 32px rgba(0,0,0,.5);
    white-space:nowrap; animation:fadeIn .2s ease;
  }}
  #toast.visible {{ display:block; }}
</style>
</head>
<body>

<div id="backdrop">
  <div id="popup">
    <span id="qbadge" class="qbadge" style="display:none"></span>
    <div class="bell">🔔</div>
    <div id="from"  class="from"></div>
    <div id="title" class="title">New Reminder</div>
    <div id="recur" class="recur"></div>
    <div id="msg"   class="msg"></div>
    <div class="actions">
      <button class="btn btn-primary" onclick="openInbox()">📥 Open Inbox</button>
    </div>
    <div class="snooze-row">
      <span class="snooze-lbl">💤 SNOOZE:</span>
      <button class="btn btn-snooze" onclick="snooze(5)">5 min</button>
      <button class="btn btn-snooze" onclick="snooze(15)">15 min</button>
      <button class="btn btn-snooze" onclick="snooze(30)">30 min</button>
    </div>
  </div>
</div>

<div id="toast"></div>

<script>
(function() {{
  'use strict';

  const BRIDGE  = 'http://127.0.0.1:{BRIDGE_PORT}';
  const POLL_MS = 2000;  // poll every 2 s for fast popup delivery

  const backdrop = document.getElementById('backdrop');
  const elFrom   = document.getElementById('from');
  const elTitle  = document.getElementById('title');
  const elRecur  = document.getElementById('recur');
  const elMsg    = document.getElementById('msg');
  const elBadge  = document.getElementById('qbadge');
  const elToast  = document.getElementById('toast');

  // Restore lastSeenId from PARENT localStorage so reruns don't re-show
  // old reminders. The iframe is same-origin so parent storage is accessible.
  let lastSeenId = 0;
  try {{ lastSeenId = parseInt(window.parent.localStorage.getItem('ors_lastSeenId') || '0', 10) || 0; }} catch(e) {{}}
  let queue = [], current = null, pollTimer = null, toastTimer = null;

  // ── Make THIS iframe cover the full parent viewport ──────────────────
  function coverParent() {{
    try {{
      const s = window.frameElement.style;
      s.position = 'fixed';
      s.top      = '0';
      s.left     = '0';
      s.width    = '100vw';
      s.height   = '100vh';
      s.zIndex   = '2147483646';
      s.border   = 'none';
      s.background = 'transparent';
      s.pointerEvents = 'none';   // pass clicks through when modal is hidden
    }} catch(e) {{ console.warn('[ORS] coverParent failed:', e); }}
  }}

  function setClickable(on) {{
    try {{
      window.frameElement.style.pointerEvents = on ? 'all' : 'none';
    }} catch(e) {{}}
  }}

  // ── Audio via Web Audio API (no autoplay restriction) ────────────────
  let _audioCtx = null;
  let _chimeTimer = null;

  function _getCtx() {{
    if (!_audioCtx || _audioCtx.state === 'closed') {{
      _audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    }}
    if (_audioCtx.state === 'suspended') {{
      _audioCtx.resume();
    }}
    return _audioCtx;
  }}

  function _playOnce() {{
    try {{
      const ctx = _getCtx();
      const now = ctx.currentTime;

      function tone(freq, startTime, duration, gain) {{
        const osc = ctx.createOscillator();
        const env = ctx.createGain();
        osc.connect(env);
        env.connect(ctx.destination);
        osc.type = 'sine';
        osc.frequency.setValueAtTime(freq, startTime);
        env.gain.setValueAtTime(0, startTime);
        env.gain.linearRampToValueAtTime(gain, startTime + 0.01);
        env.gain.exponentialRampToValueAtTime(0.001, startTime + duration);
        osc.start(startTime);
        osc.stop(startTime + duration);
      }}

      tone(880, now, 1.2, 0.5);
      tone(1108.73, now + 0.18, 1.0, 0.35);
    }} catch(e) {{
      console.warn('[ORS] chime error:', e);
    }}
  }}

  function startChime() {{
    stopChime();
    _playOnce();
    _chimeTimer = setInterval(_playOnce, 2500);
  }}

  function stopChime() {{
    clearInterval(_chimeTimer);
    _chimeTimer = null;
  }}
  // ── Toast ─────────────────────────────────────────────────────────────
  function showToast(msg) {{
    elToast.textContent = msg;
    elToast.classList.add('visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => elToast.classList.remove('visible'), 3000);
  }}

  // ── Show popup ────────────────────────────────────────────────────────
  function showNext() {{
    if (!queue.length) return;
    current = queue.shift();
    elFrom.textContent  = 'FROM: ' + (current.sender_id || current.sender_ip || 'Unknown');
    elTitle.textContent = 'New Reminder';
    elRecur.textContent = (current.recurrence && current.recurrence !== 'Once')
      ? '🔁 Repeating · ' + current.recurrence : '📌 One-time reminder';
    elMsg.textContent   = current.message || '';
    elBadge.style.display = queue.length ? 'block' : 'none';
    elBadge.textContent   = queue.length ? '+' + queue.length + ' more' : '';
    backdrop.classList.add('visible');
    setClickable(true);
    startChime();   // 🔔 loop until user acts
  }}

  // ── Actions ───────────────────────────────────────────────────────────
  // Chime stops on snooze, but restarts when snooze time expires.
  // Chime stops permanently only when user clicks "Open Inbox".
  let _snoozeReChimeTimer = null;

  window.snooze = async function(minutes) {{
    if (!current) return;
    stopChime();
    clearTimeout(_snoozeReChimeTimer);
    const id = current.id;
    backdrop.classList.remove('visible');
    setClickable(false);
    current = null;
    try {{
      await fetch(BRIDGE + '/api/snooze', {{
        method:'POST',
        headers:{{'Content-Type':'application/json'}},
        body:JSON.stringify({{id, minutes}})
      }});
    }} catch(e) {{}}
    showToast('💤 Snoozed ' + minutes + ' min');
    // Re-chime when snooze expires (bridge will re-queue it, but also
    // start chime locally as immediate feedback even before next poll)
    _snoozeReChimeTimer = setTimeout(() => {{
      // If no new popup has appeared yet, start chiming to alert user
      if (!backdrop.classList.contains('visible')) {{
        startChime();
        // Stop chime after 30 s if the poll hasn't shown a new popup yet
        setTimeout(() => {{
          if (!backdrop.classList.contains('visible')) stopChime();
        }}, 30000);
      }}
    }}, minutes * 60 * 1000);
    if (queue.length) setTimeout(showNext, 500);
  }};

  window.openInbox = function() {{
    stopChime();
    clearTimeout(_snoozeReChimeTimer);  // cancel any pending snooze re-chime
    backdrop.classList.remove('visible');
    setClickable(false);
    current = null;
    try {{
      const url = new URL(window.parent.location.href);
      url.searchParams.set('ors_nav', 'inbox');
      window.parent.location.href = url.toString();
    }} catch(e) {{
      window.parent.postMessage({{type:'ORS_OPEN_INBOX'}}, '*');
    }}
  }};

  // ── Poll bridge ───────────────────────────────────────────────────────
  async function poll() {{
    try {{
      const res  = await fetch(BRIDGE + '/api/pending?after=' + lastSeenId, {{cache:'no-store'}});
      if (!res.ok) return;
      const rows = await res.json();
      for (const r of rows) {{
        if (r.id > lastSeenId) {{
          lastSeenId = r.id;
          try {{ window.parent.localStorage.setItem('ors_lastSeenId', lastSeenId); }} catch(e) {{}}
        }}
        if (!queue.find(q => q.id === r.id) && (!current || current.id !== r.id))
          queue.push(r);
      }}
      if (queue.length && !current) showNext();
    }} catch(e) {{}}
  }}

  function startPolling() {{ if (!pollTimer) {{ poll(); pollTimer = setInterval(poll, POLL_MS); }} }}
  function stopPolling()  {{ clearInterval(pollTimer); pollTimer = null; }}

  // ── Service Worker ────────────────────────────────────────────────────
  async function registerSW() {{
    if (!('serviceWorker' in navigator)) return;
    try {{
      const blob  = new Blob([`{sw_escaped}`], {{type:'application/javascript'}});
      const swUrl = URL.createObjectURL(blob);
      const reg   = await navigator.serviceWorker.register(swUrl, {{scope:'/'}});
      navigator.serviceWorker.addEventListener('message', e => {{
        if (e.data?.type === 'OPEN_INBOX') window.openInbox();
      }});
      function tellSW(type) {{
        const sw = reg.active || reg.installing || reg.waiting;
        if (sw) sw.postMessage({{type, payload:{{lastSeen:lastSeenId, port:{BRIDGE_PORT}}}}});
      }}
      document.addEventListener('visibilitychange', () => {{
        if (document.hidden) {{ stopPolling(); setTimeout(()=>tellSW('START_POLL'),200); }}
        else {{ tellSW('STOP_POLL'); startPolling(); }}
      }});
    }} catch(e) {{ console.warn('[ORS] SW skipped:', e.message); }}
  }}

  // ── Boot ──────────────────────────────────────────────────────────────
  async function boot() {{
    coverParent();
    // Ask parent to grant autoplay permission on this iframe element
    try {{
      if (window.frameElement) {{
        window.frameElement.setAttribute('allow', 'autoplay');
      }}
    }} catch(e) {{}}
    if ('Notification' in window && Notification.permission === 'default')
      await Notification.requestPermission();
    await registerSW();
    startPolling();
  }}

  document.readyState === 'loading'
    ? document.addEventListener('DOMContentLoaded', boot)
    : boot();
}})();
</script>
</body>
</html>""", height=0, scrolling=False)

# ═════════════════════════════════════════════════════════════════════════════
#  SIDEBAR  (real-time via @st.fragment)
# ═════════════════════════════════════════════════════════════════════════════

@st.fragment(run_every=3)
def render_sidebar_live(app: AppState):
    """
    Auto-refreshes every 3 s.
    Only handles: server banner, live dot, inbox alert, notification feed.
    The radio lives OUTSIDE this fragment so page changes take full effect.
    """
    new_events = app.drain_queue()
    if new_events:
        for ev in new_events:
            st.session_state.notifications.append(ev)

    notifs       = get_notifications()
    active_count = len(app.db.get_active_received())

    # ── Server banner ─────────────────────────────────────────────────────
    port = app.cfg.get("listen_port", 5000)
    ip   = app.get_my_ip()
    if app.server.running:
        st.markdown(
            f'<div class="server-banner"><span class="dot-green"></span>'
            f'<span>Running · <b>{ip}</b>:{port}</span></div>',
            unsafe_allow_html=True)
    else:
        st.markdown(
            '<div class="server-banner"><span class="dot-red"></span>'
            '<span>Server stopped</span></div>', unsafe_allow_html=True)
        if st.button("▶ Start Server", use_container_width=True, key="start_srv_frag"):
            ok, err = app.server.start()
            if ok: st.success("Server started.")
            else:  st.error(err)
            st.rerun(scope="app")

    # ── Live dot + inbox alert ────────────────────────────────────────────
    st.markdown('<span class="live-dot"></span><span class="live-label">LIVE</span>',
                unsafe_allow_html=True)
    if active_count:
        st.markdown(
            f'<div class="alert-warn" style="padding:.5rem .8rem;margin:.4rem 0;">'
            f'🔔 <b>{active_count}</b> inbox item(s) need action</div>',
            unsafe_allow_html=True)

    # ── Notification feed ─────────────────────────────────────────────────
    if notifs:
        st.markdown(f"**🔔 {len(notifs)} new event(s)**")
        for n in notifs[:5]:
            t = n.get("type", "")
            if   t == "reminder": st.info(f"New reminder from {n.get('sender_id','?')}")
            elif t == "receipt":  st.success(f"Receipt received for #{n.get('rid')}")
            elif t == "verify":   st.success(f"Receipt verified for #{n.get('local_id')}")
            elif t == "reject":   st.warning(f"Receipt rejected for #{n.get('local_id')}")
            elif t == "sent":     st.success(f"Reminder #{n.get('rid')} delivered")
            elif t == "failed":   st.error(f"Reminder #{n.get('rid')} failed: {n.get('error','')}")
        if st.button("Clear all", use_container_width=True, key="clear_notifs_frag"):
            clear_notifications()
            st.rerun(scope="app")
    else:
        st.caption("No new events.")


def render_sidebar(app: AppState):
    """
    Static radio is OUTSIDE any fragment so clicking it triggers a full
    app rerun and the correct page renders immediately.
    The live fragment below it handles server status / notifications.
    """
    # Handle ors_nav URL param set by popup "Open Inbox" button
    if st.query_params.get("ors_nav") == "inbox":
        st.session_state.current_page = "📥 Inbox"
        st.query_params.clear()

    active_count = len(app.db.get_active_received())
    inbox_label  = "📥 Inbox" + (f" 🔴 {active_count}" if active_count else "")
    nav_options  = ["📤 Send", inbox_label, "📋 Outbox",
                    "🗂 Receipt Log", "⚙ Settings", "📜 Activity"]
    _bases       = ["📤 Send", "📥 Inbox", "📋 Outbox",
                    "🗂 Receipt Log", "⚙ Settings", "📜 Activity"]

    current     = st.session_state.get("current_page", nav_options[0])
    default_idx = 0
    for i, opt in enumerate(nav_options):
        for base in _bases:
            if base in opt and base in current:
                default_idx = i
                break

    with st.sidebar:
        st.markdown("### 📬 Office Reminder")
        st.markdown("---")

        # ── Radio outside fragment — changes trigger full reruns ──────────
        chosen = st.radio(
            "Navigate",
            nav_options,
            index=default_idx,
            label_visibility="collapsed",
            key="nav_radio",
        )
        st.session_state.current_page = chosen

        st.markdown("---")

        # ── Live section: server banner, alerts, notifications ────────────
        render_sidebar_live(app)

    return st.session_state.get("current_page", nav_options[0])


# ═════════════════════════════════════════════════════════════════════════════
#  REGISTERED DEVICES  helpers
# ═════════════════════════════════════════════════════════════════════════════

def get_registered_devices(app: AppState) -> list:
    """Return list of {ip, name} dicts from config, always as a list."""
    return list(app.cfg.get("registered_devices", []))


# ─────────────────────────────────────────────────────────────────────────────
#  LAN DEVICE CACHE  (populated on startup + on-demand refresh)
# ─────────────────────────────────────────────────────────────────────────────

import threading as _threading
import socket as _socket
import subprocess as _subprocess
import sys as _sys
import re as _re
import shutil as _shutil

_lan_cache: dict = {}          # ip → device_name
_lan_cache_lock  = _threading.Lock()
_lan_scan_done   = _threading.Event()


def _clean_name(name: str) -> str:
    short = name.split(".")[0].strip().upper()
    if short and not short.replace("-", "").replace("_", "").isdigit():
        return short
    return ""


def _netbios_query(ip: str) -> str:
    """Raw UDP NetBIOS Node Status — works on Windows/Samba, no tools needed."""
    try:
        packet = (b"\xab\xcd\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00"
                  b"\x20CKAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\x00\x00\x21\x00\x01")
        sock = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
        sock.settimeout(0.8)
        sock.sendto(packet, (ip, 137))
        data, _ = sock.recvfrom(1024)
        sock.close()
        if len(data) > 57:
            num_names = data[56]
            offset = 57
            for _ in range(num_names):
                if offset + 18 > len(data):
                    break
                raw  = data[offset:offset+15].decode("ascii", errors="replace").strip()
                fb   = data[offset+15]
                nt   = data[offset+16]
                if not (fb & 0x80) and nt == 0x00:
                    c = _clean_name(raw)
                    if c:
                        return c
                offset += 18
    except Exception:
        pass
    return ""


def _rdns_query(ip: str) -> str:
    try:
        return _clean_name(_socket.gethostbyaddr(ip)[0])
    except Exception:
        return ""


def _get_local_subnets() -> list:
    """Return list of (network_address, prefix) for all local LAN interfaces."""
    subnets = []
    try:
        import ipaddress
        if _sys.platform == "win32":
            out = _subprocess.check_output(
                ["ipconfig"], timeout=5,
                creationflags=0x08000000,
                stderr=_subprocess.DEVNULL,
            ).decode(errors="replace")
            ip_re   = _re.compile(r"IPv4 Address.*?:\s*([\d.]+)")
            mask_re = _re.compile(r"Subnet Mask.*?:\s*([\d.]+)")
            ips, masks = ip_re.findall(out), mask_re.findall(out)
            for ip, mask in zip(ips, masks):
                try:
                    net = ipaddress.IPv4Network(f"{ip}/{mask}", strict=False)
                    if not net.is_loopback and net.num_addresses <= 1024:
                        subnets.append(net)
                except Exception:
                    pass
        else:
            out = _subprocess.check_output(
                ["ip", "addr"], timeout=5, stderr=_subprocess.DEVNULL,
            ).decode(errors="replace")
            for m in _re.finditer(r"inet ([\d.]+/\d+)", out):
                try:
                    net = ipaddress.IPv4Network(m.group(1), strict=False)
                    if not net.is_loopback and net.num_addresses <= 1024:
                        subnets.append(net)
                except Exception:
                    pass
    except Exception:
        pass
    return subnets


def _ping_ip(ip: str) -> bool:
    """Fast silent ping — just to populate ARP table."""
    try:
        if _sys.platform == "win32":
            r = _subprocess.run(
                ["ping", "-n", "1", "-w", "300", ip],
                timeout=1, stdout=_subprocess.DEVNULL,
                stderr=_subprocess.DEVNULL,
                creationflags=0x08000000,
            )
        else:
            r = _subprocess.run(
                ["ping", "-c", "1", "-W", "1", ip],
                timeout=2, stdout=_subprocess.DEVNULL,
                stderr=_subprocess.DEVNULL,
            )
        return r.returncode == 0
    except Exception:
        return False


def _read_arp_table() -> dict:
    """
    Read the OS ARP table — returns {ip: mac} for all known hosts.
    This is the key: after a broadcast ping sweep, ALL responding
    devices appear here even if we never explicitly pinged them.
    """
    result = {}
    try:
        if _sys.platform == "win32":
            out = _subprocess.check_output(
                ["arp", "-a"], timeout=5,
                creationflags=0x08000000,
                stderr=_subprocess.DEVNULL,
            ).decode(errors="replace")
            for line in out.splitlines():
                m = _re.match(r"\s*([\d.]+)\s+([0-9a-fA-F\-:]{17})", line)
                if m:
                    result[m.group(1)] = m.group(2)
        else:
            # Try /proc/net/arp first (Linux, no subprocess needed)
            try:
                with open("/proc/net/arp") as f:
                    for line in f.readlines()[1:]:
                        parts = line.split()
                        if len(parts) >= 4 and parts[2] != "0x0":
                            result[parts[0]] = parts[3]
            except Exception:
                out = _subprocess.check_output(
                    ["arp", "-a"], timeout=5, stderr=_subprocess.DEVNULL,
                ).decode(errors="replace")
                for m in _re.finditer(r"\(([\d.]+)\) at ([0-9a-fA-F:]{17})", out):
                    result[m.group(1)] = m.group(2)
    except Exception:
        pass
    return result


def _broadcast_ping_sweep(subnet) -> None:
    """
    Ping every host in the subnet concurrently using threads.
    This populates the OS ARP table so _read_arp_table() sees all live hosts.
    Uses a semaphore to cap concurrent pings at 50.
    """
    import ipaddress
    hosts = list(subnet.hosts())
    sem   = _threading.Semaphore(50)

    def _ping_one(ip_str):
        with sem:
            _ping_ip(ip_str)

    threads = [_threading.Thread(target=_ping_one, args=(str(h),), daemon=True)
               for h in hosts]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=3)


def _resolve_name_for_ip(ip: str) -> str:
    """Try NetBIOS then rDNS for a single IP."""
    n = _netbios_query(ip)
    if n:
        return n
    return _rdns_query(ip)


def _run_lan_scan() -> None:
    """
    Full LAN discovery pipeline:
      1. Broadcast ping sweep  → populates OS ARP table
      2. Read ARP table        → get all live IPs
      3. NetBIOS + rDNS query  → resolve names concurrently
      4. Store in _lan_cache
    """
    global _lan_cache
    subnets = _get_local_subnets()
    if not subnets:
        _lan_scan_done.set()
        return

    # Step 1: sweep all subnets concurrently
    sweep_threads = [_threading.Thread(target=_broadcast_ping_sweep,
                                       args=(sn,), daemon=True)
                     for sn in subnets]
    for t in sweep_threads:
        t.start()
    for t in sweep_threads:
        t.join(timeout=5)

    # Step 2: read ARP table
    arp = _read_arp_table()
    live_ips = list(arp.keys())

    # Step 3: resolve names concurrently (cap at 30 threads)
    sem = _threading.Semaphore(30)
    local_results = {}
    lock = _threading.Lock()

    def _resolve_one(ip_str):
        with sem:
            name = _resolve_name_for_ip(ip_str)
            if name:
                with lock:
                    local_results[ip_str] = name

    threads = [_threading.Thread(target=_resolve_one, args=(ip,), daemon=True)
               for ip in live_ips]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)

    with _lan_cache_lock:
        _lan_cache.update(local_results)

    _lan_scan_done.set()


def start_lan_scan_background() -> None:
    """Launch the full LAN scan in a daemon thread. Call once at startup."""
    t = _threading.Thread(target=_run_lan_scan, daemon=True)
    t.start()


def resolve_device_name(ip: str) -> str:
    """
    Look up a device name by IP.
    - Returns instantly from cache if the LAN scan already found it.
    - If not cached yet, waits up to 2s for the background scan to finish,
      then falls back to a direct single-IP query.
    """
    # Check cache first
    with _lan_cache_lock:
        cached = _lan_cache.get(ip, "")
    if cached:
        return cached

    # Wait briefly for background scan to finish
    _lan_scan_done.wait(timeout=2)

    with _lan_cache_lock:
        cached = _lan_cache.get(ip, "")
    if cached:
        return cached

    # Still not found — do a direct targeted lookup for this specific IP
    # (handles IPs outside our subnet or scan timing issues)
    _ping_ip(ip)   # ensure ARP entry exists
    name = _resolve_name_for_ip(ip)
    if name:
        with _lan_cache_lock:
            _lan_cache[ip] = name
    return name


def save_registered_device(app: AppState, ip: str, name: str):
    """Upsert a device by IP — updates name if IP already exists."""
    devices = get_registered_devices(app)
    for d in devices:
        if d["ip"] == ip:
            d["name"] = name
            app.cfg["registered_devices"] = devices
            save_config(app.cfg)
            return
    devices.append({"ip": ip, "name": name})
    app.cfg["registered_devices"] = devices
    # Also add to recent_ips
    recent = app.cfg.get("recent_ips", [])
    if ip in recent:
        recent.remove(ip)
    recent.insert(0, ip)
    app.cfg["recent_ips"] = recent[:15]
    save_config(app.cfg)



@st.fragment(run_every=5)
def render_quick_stats(app: AppState):
    """Auto-refreshing Quick Stats — polls the DB every 5 s independently."""
    all_sent     = app.db.get_all_sent()
    all_received = app.db.get_all_received()

    st.markdown("### 📊 Quick Stats")

    # ── Outbox (sender side) ──────────────────────────────────────────
    st.markdown(
        '<div style="font-family:var(--mono);font-size:.68rem;color:var(--muted);'
        'letter-spacing:.05em;margin-bottom:.3rem;">OUTBOX</div>',
        unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    c1.metric("⌛ Awaiting",  len([r for r in all_sent if r["status"] == ST_AWAITING]))
    c2.metric("✅ Verified",  len([r for r in all_sent if r["status"] in (ST_VERIFIED, ST_COMPLETE)]))
    c3.metric("💥 Failed",    len([r for r in all_sent if r["status"] == "FAILED"]))

    # ── Inbox (receiver side) ─────────────────────────────────────────
    st.markdown(
        '<div style="font-family:var(--mono);font-size:.68rem;color:var(--muted);'
        'letter-spacing:.05em;margin:.6rem 0 .3rem;">INBOX</div>',
        unsafe_allow_html=True)
    d1, d2, d3 = st.columns(3)
    d1.metric("🔔 Active",   len([r for r in all_received if r["status"] == RS_ACTIVE]))
    d2.metric("✅ Verified", len([r for r in all_received if r["status"] == RS_VERIFIED]))
    d3.metric("💤 Snoozed",  len([r for r in all_received if r["status"] == RS_SNOOZED]))


# ═════════════════════════════════════════════════════════════════════════════
#  PAGE: SEND
# ═════════════════════════════════════════════════════════════════════════════

def page_send(app: AppState):
    st.markdown("# 📤 Send a Reminder")

    # ── Clear all fields if a successful send was flagged last run ────────
    if st.session_state.get("send_clear_pending"):
        st.session_state.send_clear_pending = False
        for _k in ("send_message", "send_attachment", "send_recurrence"):
            if _k in st.session_state:
                del st.session_state[_k]

    # Ping-gate: which IP has been successfully pinged this session?
    ping_verified_ip = st.session_state.get("ping_verified_ip", "")
    expander_locked  = not bool(ping_verified_ip)   # ← add this
    

    col1, col2 = st.columns([3, 2], gap="large")

    # ── col2: Test Connection FIRST (gates the register expander) ─────────
    with col2:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### 🔗 Test Connection")
        test_ip   = st.text_input("Test IP", value=ping_verified_ip or "", key="test_ip")
        test_port = st.number_input("Test Port", 1, 65535,
                                    int(app.cfg.get("default_port", 5000)), key="test_port")
        if st.button("🔗 Ping", use_container_width=True):
            if not test_ip:
                st.warning("Enter an IP to test.")
            else:
                with st.spinner("Testing…"):
                    ok, resp = Transport.transact(
                        test_ip, test_port, app.cfg, "PING",
                        {"reminder_id": "0", "message": "ping"})
                if ok:
                    st.success("✅ Reachable — server responded.")
                    st.session_state.ping_verified_ip = test_ip
                    # Pre-fill the register IP for convenience
                    st.session_state["reg_ip"] = test_ip
                    st.rerun()
                else:
                    st.session_state.ping_verified_ip = ""
                    st.error(f"❌ {resp.get('error', 'No response')}")
        st.markdown('</div>', unsafe_allow_html=True)

        render_quick_stats(app)

    # ── col1: Target, Register, Message, Schedule ─────────────────────────
    with col1:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### Target")

        # ── Build dropdown options from registered devices + recent IPs ──
        devices  = get_registered_devices(app)
        dev_map  = {d["ip"]: d["name"] for d in devices}

        recent_raw = app.cfg.get("recent_ips", [])
        all_ips    = list(dict.fromkeys(
            [d["ip"] for d in devices] +
            [ip for ip in recent_raw if ip not in dev_map]
        ))

        def _ip_label(ip):
            name = dev_map.get(ip, "")
            return f"{ip} ({name})" if name else ip

        ip_options    = [_ip_label(ip) for ip in all_ips] if all_ips else [""]
        selected_label = st.selectbox("Device / IP Address", options=ip_options, index=0)

        import re as _re
        _ip_match = _re.match(r"^([\d.]+)", selected_label or "")
        target_ip = _ip_match.group(1) if _ip_match else (selected_label or "")

        # ── Register a new device (locked until a ping succeeds) ──────────
        if "reg_name_pending" not in st.session_state:
            st.session_state.reg_name_pending = ""
        if "reg_saved_msg" not in st.session_state:
            st.session_state.reg_saved_msg = ""

        expander_label = (
            f"➕ Register device  ✅ ({ping_verified_ip})"
            if ping_verified_ip
            else "➕ Register a new device  🔒 Ping an IP first via Test Connection →"
        )

        with st.expander(expander_label):
            if expander_locked:
                st.markdown(
                    '<div class="alert-warn" style="margin:0;">'
                    '🔒 Use <b>Test Connection → 🔗 Ping</b> on the right to verify '
                    'an IP before registering a device.</div>',
                    unsafe_allow_html=True)
            else:
                # Apply any pending pre-fill BEFORE the widget renders
                if st.session_state.reg_name_pending:
                    st.session_state["reg_name"] = st.session_state.reg_name_pending
                    st.session_state.reg_name_pending = ""

                rc1, rc2 = st.columns([2, 3])
                with rc1:
                    new_dev_ip = st.text_input(
                        "IP Address", placeholder="192.168.1.100", key="reg_ip")
                with rc2:
                    lookup_cols = st.columns([3, 1])
                    with lookup_cols[0]:
                        new_dev_name = st.text_input(
                            "Device Name",
                            placeholder="e.g. RILOCO  (or click 🔍)",
                            key="reg_name",
                        )
                    with lookup_cols[1]:
                        st.markdown("<br>", unsafe_allow_html=True)
                        if st.button("🔍", key="reg_lookup", use_container_width=True,
                                     help="Auto-detect device name from IP via reverse DNS"):
                            ip_to_lookup = new_dev_ip.strip()
                            if not valid_ip(ip_to_lookup):
                                st.error("❌ Enter a valid IP first.")
                            else:
                                with st.spinner("Looking up…"):
                                    resolved = resolve_device_name(ip_to_lookup)
                                if resolved:
                                    st.session_state.reg_name_pending = resolved
                                    st.rerun()
                                else:
                                    st.warning("⚠ Could not auto-detect. Enter name manually.")

                if st.session_state.reg_saved_msg:
                    st.success(st.session_state.reg_saved_msg)
                    st.session_state.reg_saved_msg = ""

                save_cols = st.columns([3, 1])
                with save_cols[1]:
                    if st.button("💾 Save Device", key="reg_save",
                                 use_container_width=True, type="primary"):
                        if not valid_ip(new_dev_ip.strip()):
                            st.error("❌ Invalid IP address.")
                        elif not new_dev_name.strip():
                            st.error("❌ Device name is required.")
                        else:
                            save_registered_device(
                                app, new_dev_ip.strip(), new_dev_name.strip().upper())
                            st.session_state.reg_name_pending = ""
                            st.session_state.reg_saved_msg = (
                                f"✅ Registered **{new_dev_ip.strip()}** as "
                                f"**{new_dev_name.strip().upper()}**"
                            )
                            st.session_state.ping_verified_ip = ""
                            st.rerun()

        col_p, col_r = st.columns(2)
        with col_p:
            port = st.number_input(
                "Port", 1, 65535, int(app.cfg.get("default_port", 5000)))
        with col_r:
            recurrence = st.selectbox(
                "Recurrence", RECURRENCE_OPTIONS, key="send_recurrence")

        st.markdown("### Message")
        message = st.text_area(
            "", placeholder="Type your reminder message…",
            max_chars=500, height=120, label_visibility="collapsed",
            key="send_message")
        st.caption(f"{len(message)} / 500 characters")

        st.markdown("### 📎 Attachment *(optional)*")
        attachment_file = st.file_uploader(
            "Attach a file the receiver must comply with",
            key="send_attachment",
            label_visibility="collapsed",
            help="PDF, Word, Excel, PowerPoint, images — max 8 MB",
        )
        if attachment_file:
            fsize = len(attachment_file.getvalue())
            st.markdown(
                f'<div class="alert-info" style="padding:.5rem .9rem;font-size:.82rem;">'
                f'📎 <b>{html_lib.escape(attachment_file.name)}</b> &nbsp;'
                f'<span style="color:var(--muted);">({fsize/1024:.1f} KB)</span></div>',
                unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### Schedule")
        col_d, col_t = st.columns(2)
        with col_d:
            sched_date = st.date_input("Date", value=datetime.now().date())
        with col_t:
            sched_time = st.time_input(
                "Time", value=(datetime.now() + timedelta(minutes=5)).time())
        st.markdown('</div>', unsafe_allow_html=True)

        col_now, col_sched, _ = st.columns([1, 1, 2])
        with col_now:
            send_now = st.button("⚡ Send Now", type="primary", use_container_width=True)
        with col_sched:
            schedule = st.button("🕐 Schedule", use_container_width=True)

    if send_now or schedule:
        ok_ip  = valid_ip(target_ip) if target_ip else False
        ok_msg, msg_err = valid_message(message)
        if not target_ip or not ok_ip:
            st.error("❌ Enter a valid IPv4 address.")
        elif not ok_msg:
            st.error(f"❌ {msg_err}")
        else:
            sched_dt = datetime.now() if send_now else datetime.combine(sched_date, sched_time)
            if not send_now and sched_dt <= datetime.now():
                st.error("❌ Scheduled time must be in the future.")
                return
            att_data = attachment_file.getvalue() if attachment_file else None
            att_name = attachment_file.name       if attachment_file else ""
            if att_data and len(att_data) > 8 * 1024 * 1024:
                st.error("❌ Attachment exceeds 8 MB limit.")
                return

            rid = app.db.add_sent(message, target_ip, port, sched_dt, recurrence,
                                  attachment_data=att_data, attachment_name=att_name)
            recent_ips = app.cfg.get("recent_ips", [])
            if target_ip in recent_ips:
                recent_ips.remove(target_ip)
            recent_ips.insert(0, target_ip)
            app.cfg["recent_ips"] = recent_ips[:15]
            save_config(app.cfg)

            if send_now:
                with col2, st.spinner("Sending…"):
                    ok, resp = app.scheduler.send_now(
                        message, target_ip, port, rid, recurrence,
                        attachment_data=att_data, attachment_name=att_name)
                    if ok and resp.get("type") == "ACK":
                        app.db.update_sent(rid, ST_AWAITING)
                        st.success(f"✅ Reminder #{rid} delivered! Awaiting receipt.")
                        st.session_state.send_clear_pending = True
                        st.rerun()
                    else:
                        err = resp.get("error", str(resp))
                        app.db.update_sent(rid, "FAILED", error=err)
                        st.error(f"❌ Failed: {err}")
            else:
                rec_str = f" ({recurrence})" if recurrence != "Once" else ""
                st.success(
                    f"✅ Reminder #{rid} scheduled for {sched_dt:%Y-%m-%d %H:%M}{rec_str}")
                st.session_state.send_clear_pending = True
                st.rerun()


# ═════════════════════════════════════════════════════════════════════════════
#  PAGE: INBOX
# ═════════════════════════════════════════════════════════════════════════════

def page_inbox(app: AppState):
    st.markdown("# 📥 Inbox")
    received = app.db.get_all_received()
    if not received:
        st.markdown('<div class="alert-info">📭 No reminders received yet.</div>', unsafe_allow_html=True)
        return
    active = [r for r in received if r["status"] in (RS_ACTIVE, RS_SNOOZED)]
    if active:
        st.markdown(f'<div class="alert-warn">🔔 <b>{len(active)}</b> reminder(s) need your action.</div>',
                    unsafe_allow_html=True)
    for row in received:
        _render_inbox_row(app, row)


def _render_inbox_row(app: AppState, row):
    status    = row["status"]
    sender    = row["sender_id"] or row["sender_ip"]
    rec_badge = f"🔁 {row['recurrence']}" if row["recurrence"] != "Once" else "📌 Once"

    with st.expander(
        f"#{row['id']}  ·  From {sender}  ·  {row['received_at']}  ·  {rec_badge}",
        expanded=(status in (RS_ACTIVE, RS_SNOOZED))
    ):
        col_msg, col_act = st.columns([3, 2], gap="large")
        with col_msg:
            st.markdown(f'<div class="card-tight">{row["message"]}</div>', unsafe_allow_html=True)
            st.markdown(f'**Status:** {status_badge(status)}', unsafe_allow_html=True)
            if status == RS_REJECTED and row["reject_reason"]:
                st.markdown(f'<div class="reason-box">❌ <b>Rejected:</b> {row["reject_reason"]}</div>',
                            unsafe_allow_html=True)

            # ── Sender attachment ─────────────────────────────────────────────
            att_path = row["attachment_path"] if row["attachment_path"] else ""
            att_name = row["attachment_name"] if row["attachment_name"] else ""
            if att_path and os.path.exists(att_path) and att_name:
                st.markdown(
                    f'<div style="background:rgba(245,166,35,.08);border:1px solid rgba(245,166,35,.3);'
                    f'border-radius:8px;padding:.55rem .9rem;margin:.4rem 0;">' 
                    f'<span style="font-family:var(--mono);font-size:.7rem;color:#f5a623;'
                    f'letter-spacing:.05em;">📎 ATTACHMENT FROM SENDER</span><br/>' 
                    f'<b style="font-size:.88rem;">{html_lib.escape(att_name)}</b></div>',
                    unsafe_allow_html=True)
                att_toggle = f"show_att_inbox_{row['id']}"
                if att_toggle not in st.session_state:
                    st.session_state[att_toggle] = False
                att_btns = st.columns([1, 1, 2])
                with att_btns[0]:
                    lbl = "🙈 Hide" if st.session_state[att_toggle] else "👁 View"
                    if st.button(lbl, key=f"att_view_inbox_{row['id']}", use_container_width=True):
                        st.session_state[att_toggle] = not st.session_state[att_toggle]
                        st.rerun()
                with att_btns[1]:
                    with open(att_path, "rb") as _af:
                        st.download_button("⬇ Download", data=_af.read(),
                                           file_name=att_name,
                                           key=f"att_dl_inbox_{row['id']}",
                                           use_container_width=True)
                if st.session_state[att_toggle]:
                    render_document_preview(att_path, key_prefix=f"att_inbox_{row['id']}")
                st.markdown("---")

            if row["receipt_path"] and os.path.exists(row["receipt_path"]):
                rpath = row["receipt_path"]
                toggle_key = f"show_preview_inbox_{row['id']}"
                if toggle_key not in st.session_state:
                    st.session_state[toggle_key] = False
                btn_cols = st.columns([1, 1, 2])
                with btn_cols[0]:
                    btn_lbl = "🙈 Hide" if st.session_state[toggle_key] else "👁 Preview"
                    if st.button(btn_lbl, key=f"btn_prev_inbox_{row['id']}", use_container_width=True):
                        st.session_state[toggle_key] = not st.session_state[toggle_key]
                        st.rerun()
                with btn_cols[1]:
                    receipt_download_button(rpath, "⬇ Download", key=f"inbox_dl_{row['id']}")
                if st.session_state[toggle_key]:
                    render_document_preview(rpath, key_prefix=f"inbox_{row['id']}")
        with col_act:
            if status in (RS_ACTIVE, RS_SNOOZED, RS_REJECTED):
                st.markdown("**Upload Receipt**")
                uploaded = st.file_uploader("Choose file", key=f"upload_{row['id']}",
                                             label_visibility="collapsed")
                if uploaded and st.button("📎 Send Receipt", key=f"send_{row['id']}",
                                           use_container_width=True, type="primary"):
                    file_data = uploaded.read()
                    try: sp = int(row["sender_port"] or app.cfg.get("listen_port", 5000))
                    except: sp = int(app.cfg.get("listen_port", 5000))
                    with st.spinner("Uploading…"):
                        ok, resp = ReceiptUploader(app.cfg).upload(
                            row["sender_ip"], sp, row["reminder_id"], file_data, uploaded.name)
                    if ok:
                        app.db.save_receipt_to_received(row["id"], file_data, uploaded.name)
                        st.success("✅ Receipt sent!"); st.rerun()
                    else:
                        st.error(f"❌ {resp.get('error',str(resp)) if isinstance(resp,dict) else resp}")
            elif status == RS_UPLOADED:
                st.markdown('<div class="alert-info">📎 Awaiting verification from sender.</div>',
                            unsafe_allow_html=True)
            elif status == RS_VERIFIED:
                st.markdown('<div class="alert-success">✅ Verified by sender.</div>', unsafe_allow_html=True)

            can_delete = (status == RS_VERIFIED)
            if st.button("🗑 Delete", key=f"del_recv_{row['id']}",
                         disabled=not can_delete,
                         help="Can only delete after the receipt has been verified" if not can_delete else None):
                app.db.delete_received(row["id"]); st.rerun()
            if not can_delete:
                st.caption("🔒 Deletion locked until verified")


# ═════════════════════════════════════════════════════════════════════════════
#  PAGE: OUTBOX
# ═════════════════════════════════════════════════════════════════════════════

def page_outbox(app: AppState):
    st.markdown("# 📋 Outbox")
    sent = app.db.get_all_sent()
    if not sent:
        st.markdown('<div class="alert-info">📭 No reminders sent yet.</div>', unsafe_allow_html=True)
        return
    awaiting = [r for r in sent if r["status"] == ST_AWAITING]
    if awaiting:
        st.markdown(f'<div class="alert-warn">⌛ <b>{len(awaiting)}</b> reminder(s) awaiting receipt.</div>',
                    unsafe_allow_html=True)
    for row in sent:
        _render_outbox_row(app, row)


def _render_outbox_row(app: AppState, row):
    status      = row["status"]
    rpath       = row["receipt_path"]
    has_receipt = bool(rpath and os.path.exists(rpath))
    rec_badge   = f"🔁 {row['recurrence']}" if row["recurrence"] != "Once" else "📌 Once"

    with st.expander(
        f"#{row['id']}  ·  → {row['target_ip']}:{row['port']}  ·  {row['scheduled_time']}  ·  {rec_badge}",
        expanded=(status == ST_AWAITING and has_receipt)
    ):
        col_msg, col_act = st.columns([3, 2], gap="large")
        with col_msg:
            st.markdown(f'<div class="card-tight">{row["message"]}</div>', unsafe_allow_html=True)
            st.markdown(f'**Status:** {status_badge(status)}', unsafe_allow_html=True)
            if row["last_error"]: st.caption(f"Error: {row['last_error']}")

            # ── Attached file sent with this reminder ─────────────────────────
            o_att_path = row["attachment_path"] if row["attachment_path"] else ""
            o_att_name = row["attachment_name"] if row["attachment_name"] else ""
            if o_att_path and os.path.exists(o_att_path) and o_att_name:
                st.markdown(
                    f'<div style="background:rgba(91,141,238,.08);border:1px solid rgba(91,141,238,.3);'
                    f'border-radius:8px;padding:.55rem .9rem;margin:.4rem 0;">' 
                    f'<span style="font-family:var(--mono);font-size:.7rem;color:#5b8dee;'
                    f'letter-spacing:.05em;">📎 SENT ATTACHMENT</span><br/>' 
                    f'<b style="font-size:.88rem;">{html_lib.escape(o_att_name)}</b></div>',
                    unsafe_allow_html=True)
                o_att_toggle = f"show_att_outbox_{row['id']}"
                if o_att_toggle not in st.session_state:
                    st.session_state[o_att_toggle] = False
                o_att_btns = st.columns([1, 1, 2])
                with o_att_btns[0]:
                    o_lbl = "🙈 Hide" if st.session_state[o_att_toggle] else "👁 View"
                    if st.button(o_lbl, key=f"att_view_outbox_{row['id']}", use_container_width=True):
                        st.session_state[o_att_toggle] = not st.session_state[o_att_toggle]
                        st.rerun()
                with o_att_btns[1]:
                    with open(o_att_path, "rb") as _oaf:
                        st.download_button("⬇ Download", data=_oaf.read(),
                                           file_name=o_att_name,
                                           key=f"att_dl_outbox_{row['id']}",
                                           use_container_width=True)
                if st.session_state[o_att_toggle]:
                    render_document_preview(o_att_path, key_prefix=f"att_outbox_{row['id']}")
                st.markdown("---")

            if has_receipt:
                toggle_key = f"show_preview_outbox_{row['id']}"
                if toggle_key not in st.session_state:
                    st.session_state[toggle_key] = False
                btn_cols = st.columns([1, 1, 2])
                with btn_cols[0]:
                    btn_lbl = "🙈 Hide" if st.session_state[toggle_key] else "👁 Preview"
                    if st.button(btn_lbl, key=f"btn_prev_outbox_{row['id']}", use_container_width=True):
                        st.session_state[toggle_key] = not st.session_state[toggle_key]
                        st.rerun()
                with btn_cols[1]:
                    receipt_download_button(rpath, key=f"outbox_dl_{row['id']}")
                if st.session_state[toggle_key]:
                    render_document_preview(rpath, key_prefix=f"outbox_{row['id']}")

        with col_act:
            if status == ST_AWAITING:
                if has_receipt:
                    st.markdown("**Review Receipt**")
                    if st.button("✅ Verify", key=f"verify_{row['id']}", use_container_width=True, type="primary"):
                        rd = app.db.get_sent(row["id"])
                        with st.spinner("Sending verification…"):
                            ok, resp = app.scheduler.send_verify(rd["target_ip"], rd["port"], row["id"], True)
                        if ok:
                            app.db.update_sent_receipt(row["id"], ST_VERIFIED)
                            app.db.update_sent(row["id"], ST_COMPLETE)
                            cancelled = app.db.cancel_future_occurrences(row["id"])
                            app.db.log_receipt_event(row["id"], "SENT", "VERIFIED",
                                filename=os.path.basename(rpath), file_path=rpath,
                                peer_ip=rd["target_ip"], message_preview=rd["message"][:80],
                                notes=f"Approved. {cancelled} future occurrence(s) cancelled.")
                            st.success(f"✅ Verified! {cancelled} future occurrence(s) cancelled.")
                            st.rerun()
                        else: st.error(f"❌ {resp.get('error',str(resp))}")

                    reject_reason = st.text_area("Rejection reason", key=f"reason_{row['id']}",
                                                  height=80, placeholder="e.g. Wrong amount…")
                    if st.button("❌ Reject", key=f"reject_{row['id']}", use_container_width=True):
                        if not reject_reason.strip(): st.warning("Please enter a reason.")
                        else:
                            rd = app.db.get_sent(row["id"])
                            with st.spinner("Sending rejection…"):
                                ok, resp = app.scheduler.send_verify(rd["target_ip"], rd["port"],
                                                                     row["id"], False, reject_reason.strip())
                            if ok:
                                app.db.update_sent_receipt(row["id"], ST_REJECTED)
                                app.db.update_sent(row["id"], ST_AWAITING)
                                nxt = app.db.schedule_next_occurrence(row["id"])
                                app.db.log_receipt_event(row["id"], "SENT", "REJECTED",
                                    filename=os.path.basename(rpath), file_path=rpath,
                                    peer_ip=rd["target_ip"], message_preview=rd["message"][:80],
                                    notes=f"Rejected. Reason: {reject_reason.strip()}")
                                msg = "❌ Rejected."
                                if nxt: msg += f" Next occurrence scheduled as #{nxt}."
                                st.warning(msg); st.rerun()
                            else: st.error(f"❌ {resp.get('error',str(resp))}")
                else:
                    st.markdown('<div class="alert-info">⌛ Waiting for receiver to upload a receipt.</div>',
                                unsafe_allow_html=True)
            elif status == "FAILED":
                if st.button("🔄 Retry Now", key=f"retry_{row['id']}", use_container_width=True):
                    app.db.update_sent(row["id"], ST_PENDING); st.info("Reset to PENDING."); st.rerun()

            if st.button("🗑 Delete", key=f"del_sent_{row['id']}"):
                app.db.delete_sent(row["id"]); st.rerun()


# ═════════════════════════════════════════════════════════════════════════════
#  PAGE: RECEIPT LOG  (with rich document preview)
# ═════════════════════════════════════════════════════════════════════════════

# Map file extensions to a display type tag shown in the expander header
_EXT_LABEL = {
    ".pdf":  "PDF",
    ".docx": "DOCX", ".doc": "DOC",
    ".xlsx": "XLSX", ".xls": "XLS",
    ".pptx": "PPTX",
    ".jpg":  "JPG",  ".jpeg": "JPG", ".png": "PNG",
    ".gif":  "GIF",  ".bmp":  "BMP", ".webp": "WEBP",
}

def _file_type_badge(filename: str) -> str:
    """Returns a small styled badge string for the file type."""
    if not filename:
        return ""
    ext   = os.path.splitext(filename)[1].lower()
    label = _EXT_LABEL.get(ext, ext.lstrip(".").upper() or "FILE")
    color_map = {
        "PDF":  "#e05c5c", "DOCX": "#5b8dee", "DOC": "#5b8dee",
        "XLSX": "#3ecf8e", "XLS":  "#3ecf8e",
        "PPTX": "#f5a623",
        "JPG":  "#a78bfa", "PNG":  "#a78bfa", "GIF": "#a78bfa",
        "BMP":  "#a78bfa", "WEBP": "#a78bfa",
    }
    color = color_map.get(label, "#6b7280")
    return (
        f'<span style="display:inline-block;padding:1px 8px;border-radius:99px;'
        f'font-family:var(--mono);font-size:.65rem;font-weight:700;letter-spacing:.05em;'
        f'background:{color}22;color:{color};border:1px solid {color}44;">{label}</span>'
    )


def page_receipt_log(app: AppState):
    st.markdown("# 🗂 Receipt Log")

    # ── Filters ────────────────────────────────────────────────────────
    col_f1, col_f2, col_clear = st.columns([2, 3, 1])
    with col_f1:
        direction_filter = st.selectbox("Direction", ["All", "SENT", "RECEIVED"], key="rl_dir")
    with col_f2:
        event_filter = st.selectbox(
            "Event", ["All", "UPLOADED", "VERIFIED", "REJECTED", "RE_UPLOADED"], key="rl_event")
    with col_clear:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🗑 Clear Log", use_container_width=True):
            app.db.clear_receipt_log(); st.rerun()

    rows = app.db.get_receipt_log()
    if direction_filter != "All": rows = [r for r in rows if r["direction"] == direction_filter]
    if event_filter     != "All": rows = [r for r in rows if r["event"]     == event_filter]

    if not rows:
        st.markdown(
            '<div class="alert-info">📭 No receipt events recorded yet.</div>',
            unsafe_allow_html=True)
        return

    EC = {
        "UPLOADED":   "badge-blue",
        "VERIFIED":   "badge-green",
        "REJECTED":   "badge-red",
        "RE_UPLOADED": "badge-orange",
    }

    for r in rows:
        fname      = r["filename"] or "—"
        ftype_html = _file_type_badge(r["filename"]) if r["filename"] else ""
        has_file   = bool(r["file_path"] and os.path.exists(r["file_path"]))
        preview_key = f"preview_rl_{r['id']}"

        expander_label = (
            f'{r["event_time"]}  ·  #{r["reminder_id"]}  ·  {r["direction"]}  ·  {fname}'
        )

        with st.expander(expander_label):
            # ── Metadata row ──────────────────────────────────────────
            c1, c2 = st.columns(2)
            with c1:
                st.markdown(
                    f'**Event:** <span class="badge {EC.get(r["event"], "badge-grey")}">'
                    f'{r["event"]}</span>  {ftype_html}',
                    unsafe_allow_html=True)
                st.markdown(f'**Peer IP:** `{r["peer_ip"] or "—"}`')
                st.markdown(f'**Peer ID:** `{r["peer_id"] or "—"}`')
            with c2:
                st.markdown(f'**File:** `{fname}`')
                st.markdown(f'**Time:** `{r["event_time"]}`')
                if r["notes"]:
                    st.markdown(f'**Notes:** {r["notes"]}')

            # ── Preview + download ────────────────────────────────────
            if has_file:
                fpath = r["file_path"]
                ext   = os.path.splitext(fpath)[1].lower()

                # Toggle state key
                toggle_key = f"show_preview_{r['id']}"
                if toggle_key not in st.session_state:
                    st.session_state[toggle_key] = False

                btn_cols = st.columns([1, 1, 3])
                with btn_cols[0]:
                    btn_label = "🙈 Hide Preview" if st.session_state[toggle_key] else "👁 Preview"
                    if st.button(btn_label, key=f"btn_preview_{r['id']}", use_container_width=True):
                        st.session_state[toggle_key] = not st.session_state[toggle_key]
                        st.rerun()
                with btn_cols[1]:
                    receipt_download_button(fpath, label="⬇ Download", key=f"rl_{r['id']}")

                if st.session_state[toggle_key]:
                    render_document_preview(fpath, key_prefix=f"rl_{r['id']}")
            else:
                st.markdown(
                    '<div class="alert-warn" style="margin-top:.5rem;font-size:.82rem;">'
                    '⚠ Receipt file not found on disk.</div>',
                    unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════════════
#  PAGE: SETTINGS
# ═════════════════════════════════════════════════════════════════════════════

def page_settings(app: AppState):
    st.markdown("# ⚙ Settings")
    col1, col2 = st.columns(2, gap="large")
    with col1:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### Identity")
        sender_id    = st.text_input("Sender ID", value=app.cfg.get("sender_id",""))
        st.markdown("### Network")
        listen_port  = st.number_input("Listen Port", 1, 65535, int(app.cfg.get("listen_port",5000)))
        default_port = st.number_input("Default Target Port", 1, 65535, int(app.cfg.get("default_port",5000)))
        st.markdown("### Scheduler")
        retry_count    = st.number_input("Retry Count", 1, 10,  int(app.cfg.get("retry_count",3)))
        retry_delay    = st.number_input("Retry Delay (s)", 1, 60, int(app.cfg.get("retry_delay",5)))
        sched_interval = st.number_input("Scheduler Interval (s)", 5, 300, int(app.cfg.get("scheduler_interval",30)))
        st.markdown('</div>', unsafe_allow_html=True)
    with col2:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### SSL Certificate")
        crt = app.cfg.get("certfile", CERT_FILE)
        key = app.cfg.get("keyfile",  KEY_FILE)
        if os.path.exists(crt) and os.path.exists(key):
            st.markdown('<div class="alert-success">✅ Certificate exists.</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="alert-warn">⚠ No certificate found.</div>', unsafe_allow_html=True)
        if st.button("🔑 Generate / Regenerate Certificate", use_container_width=True):
            if app.server.running: app.server.stop()
            ok, msg = generate_cert(crt, key)
            if ok:
                st.success(f"✅ {msg}")
                ok2, err2 = app.server.start()
                if ok2: st.info("Server restarted.")
                else:   st.error(f"Restart failed: {err2}")
            else: st.error(f"❌ {msg}")
            st.rerun()
        st.markdown("### Data Paths")
        st.code(f"DB:       {DB_FILE}\nReceipts: {RECEIPT_DIR}\nLogs: {LOG_DIR}\nCert: {crt}")
        st.markdown(f"### Notification Bridge\n`http://127.0.0.1:{BRIDGE_PORT}`")
        st.caption("Lightweight HTTP API used by the browser when the tab is hidden or closed.")
        st.markdown("### Registered Devices")
        devices = get_registered_devices(app)
        if devices:
            for i, dev in enumerate(devices):
                dc1, dc2, dc3 = st.columns([2, 2, 1])
                with dc1:
                    new_ip = st.text_input("IP", value=dev["ip"],
                                           key=f"dev_ip_{i}", label_visibility="collapsed")
                with dc2:
                    new_name = st.text_input("Name", value=dev["name"],
                                             key=f"dev_name_{i}", label_visibility="collapsed")
                with dc3:
                    if st.button("🗑", key=f"dev_del_{i}", use_container_width=True,
                                 help=f"Remove {dev['ip']}"):
                        devs = get_registered_devices(app)
                        devs.pop(i)
                        app.cfg["registered_devices"] = devs
                        save_config(app.cfg)
                        st.rerun()
                # inline save on field change
                if new_ip != dev["ip"] or new_name.upper() != dev["name"]:
                    if st.button("💾 Update", key=f"dev_upd_{i}"):
                        devs = get_registered_devices(app)
                        devs[i] = {"ip": new_ip.strip(), "name": new_name.strip().upper()}
                        app.cfg["registered_devices"] = devs
                        save_config(app.cfg)
                        st.rerun()
            st.markdown("---")
            if st.button("🗑 Clear All Devices"):
                app.cfg["registered_devices"] = []; save_config(app.cfg); st.rerun()
        else:
            st.caption("No devices registered yet. Use ➕ Register on the Send page.")
        st.markdown("### Recent IPs")
        recent = app.cfg.get("recent_ips", [])
        if recent:
            dev_map_s = {d["ip"]: d["name"] for d in devices}
            for ip in recent:
                label = f"{ip} ({dev_map_s[ip]})" if ip in dev_map_s else ip
                st.code(label)
            if st.button("🗑 Clear Recent IPs"):
                app.cfg["recent_ips"] = []; save_config(app.cfg); st.rerun()
        else: st.caption("No recent IPs yet.")
        st.markdown('</div>', unsafe_allow_html=True)

    if st.button("💾 Save Settings", type="primary"):
        was = app.server.running
        if was: app.server.stop()
        app.cfg.update({"sender_id":sender_id,"listen_port":listen_port,"default_port":default_port,
                        "retry_count":retry_count,"retry_delay":retry_delay,"scheduler_interval":sched_interval})
        save_config(app.cfg); app.reload_config()
        if was:
            ok, err = app.server.start()
            if not ok: st.error(f"Restart failed: {err}")
        st.success("✅ Settings saved."); st.rerun()


# ═══════════════════════════════════════════════════════════════════════
#  PAGE: ACTIVITY LOG
# ═══════════════════════════════════════════════════════════════════════

_ACTIVITY_COLORS = {
    "--green":  "#3ecf8e",
    "--red":    "#e05c5c",
    "--orange": "#f5a623",
    "--accent": "#5b8dee",
    "--muted":  "#6b7280",
}


def _build_activity_feed(app: AppState) -> list:
    entries = []
    dev_map = {d["ip"]: d["name"] for d in get_registered_devices(app)}

    def _peer_label(ip, sender_id=""):
        name = dev_map.get(ip or "", "")
        if name:
            return f"{ip} ({name})"
        return sender_id or ip or "?"

    def _row(r) -> dict:
        """Convert sqlite3.Row (or plain dict) to a plain dict safely."""
        try:
            return dict(r)
        except Exception:
            return r

    _icons_sent = {"checkmark": "✅", "bang": "💥", "cross": "❌",
                   "clock": "⌛", "out": "📤"}

    for _r in app.db.get_all_sent():
        r      = _row(_r)
        status = r.get("status", "")
        msg    = r.get("message") or ""
        peer   = _peer_label(r.get("target_ip", ""))
        att    = f"  ·  📎 {r['attachment_name']}" if r.get("attachment_name") else ""
        color  = ("--green"  if status in (ST_VERIFIED, ST_COMPLETE)
                  else "--red"    if status in ("FAILED", ST_REJECTED)
                  else "--orange" if status == ST_AWAITING
                  else "--muted")
        icon_k = ("checkmark" if status in (ST_VERIFIED, ST_COMPLETE)
                  else "bang"   if status == "FAILED"
                  else "cross"  if status == ST_REJECTED
                  else "clock"  if status == ST_AWAITING
                  else "out")
        tag_cls = ("badge-green"  if status in (ST_VERIFIED, ST_COMPLETE)
                   else "badge-red"    if status in ("FAILED", ST_REJECTED)
                   else "badge-orange" if status == ST_AWAITING
                   else "badge-grey")
        entries.append({
            "ts":       r.get("scheduled_time") or r.get("created_at") or "",
            "icon":     _icons_sent[icon_k],
            "color":    color,
            "title":    f"Sent reminder to {peer}{att}",
            "detail":   msg[:100] + ("…" if len(msg) > 100 else ""),
            "tag":      status,
            "tag_cls":  tag_cls,
            "category": "Sent",
        })

    for _r in app.db.get_all_received():
        r      = _row(_r)
        status = r.get("status", "")
        msg    = r.get("message") or ""
        peer   = _peer_label(r.get("sender_ip", ""), r.get("sender_id", ""))
        att    = f"  ·  📎 {r['attachment_name']}" if r.get("attachment_name") else ""
        color  = ("--green"  if status == RS_VERIFIED
                  else "--red"    if status == RS_REJECTED
                  else "--accent" if status in (RS_SNOOZED, RS_UPLOADED)
                  else "--orange")
        icon   = ("✅" if status == RS_VERIFIED
                  else "❌" if status == RS_REJECTED
                  else "💤" if status == RS_SNOOZED
                  else "📎" if status == RS_UPLOADED
                  else "🔔")
        tag_cls = ("badge-green"  if status == RS_VERIFIED
                   else "badge-red"    if status == RS_REJECTED
                   else "badge-blue"   if status in (RS_SNOOZED, RS_UPLOADED)
                   else "badge-orange")
        entries.append({
            "ts":       r.get("received_at") or "",
            "icon":     icon,
            "color":    color,
            "title":    f"Received reminder from {peer}{att}",
            "detail":   msg[:100] + ("…" if len(msg) > 100 else ""),
            "tag":      status,
            "tag_cls":  tag_cls,
            "category": "Received",
        })

    _emeta = {
        "UPLOADED":    ("📎", "--accent",  "badge-blue",   "Receipt uploaded"),
        "VERIFIED":    ("✅", "--green",   "badge-green",  "Receipt verified"),
        "REJECTED":    ("❌", "--red",     "badge-red",    "Receipt rejected"),
        "RE_UPLOADED": ("🔄", "--orange",  "badge-orange", "Receipt re-uploaded"),
    }
    for _r in app.db.get_receipt_log():
        r    = _row(_r)
        icon, color, tag_cls, verb = _emeta.get(
            r.get("event", ""), ("📋", "--muted", "badge-grey", r.get("event", "")))
        peer   = r.get("peer_id") or r.get("peer_ip") or "?"
        fname  = r.get("filename") or ""
        notes  = r.get("notes") or ""
        detail = (notes or f"Peer: {peer}") + (f"  ·  {fname}" if fname else "")
        entries.append({
            "ts":       r.get("event_time") or "",
            "icon":     icon,
            "color":    color,
            "title":    f"{verb}  ·  #{r.get('reminder_id')}  ({r.get('direction','')})",
            "detail":   detail,
            "tag":      r.get("event", ""),
            "tag_cls":  tag_cls,
            "category": "Receipts",
        })

    entries.sort(key=lambda e: e["ts"], reverse=True)
    return entries


def _rel_time(dt: datetime) -> str:
    secs = (datetime.now() - dt).total_seconds()
    if secs < 60:    return "just now"
    if secs < 3600:  return f"{int(secs // 60)}m ago"
    if secs < 86400: return f"{int(secs // 3600)}h ago"
    days = int(secs // 86400)
    if days < 30:    return f"{days}d ago"
    return dt.strftime("%b %Y")


def page_logs(app: AppState):
    st.markdown("# 📜 Activity Log")
    st.caption("A live record of all reminder and receipt activity on this device.")

    fc1, fc2, fc3, fc4 = st.columns([2, 2, 3, 1])
    with fc1:
        category = st.selectbox("Category", ["All","Sent","Received","Receipts"], key="al_cat")
    with fc2:
        tag_filter = st.selectbox("Status / Event",
            ["All","PENDING","AWAITING_RECEIPT","COMPLETE","FAILED",
             "ACTIVE","SNOOZED","RECEIPT_UPLOADED","VERIFIED","REJECTED",
             "UPLOADED","RE_UPLOADED"], key="al_tag")
    with fc3:
        search = st.text_input("Search", placeholder="Filter by IP, device, message…", key="al_search")
    with fc4:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🔄 Refresh", use_container_width=True, key="al_refresh"):
            st.rerun()

    all_entries = _build_activity_feed(app)
    entries     = list(all_entries)

    if category   != "All": entries = [e for e in entries if e["category"] == category]
    if tag_filter != "All": entries = [e for e in entries if e["tag"]      == tag_filter]
    if search.strip():
        q = search.strip().lower()
        entries = [e for e in entries
                   if q in e["title"].lower() or q in (e["detail"] or "").lower()]

    ms1, ms2, ms3, ms4 = st.columns(4)
    ms1.metric("📤 Sent",     sum(1 for e in all_entries if e["category"] == "Sent"))
    ms2.metric("📥 Received", sum(1 for e in all_entries if e["category"] == "Received"))
    ms3.metric("✅ Verified",     sum(1 for e in all_entries if e["tag"] in ("VERIFIED","COMPLETE")))
    ms4.metric("❌ Rejected",     sum(1 for e in all_entries if e["tag"] in ("REJECTED","FAILED")))
    st.markdown("<br>", unsafe_allow_html=True)

    if not entries:
        st.markdown('<div class="alert-info">📭 No activity recorded yet.</div>', unsafe_allow_html=True)
        return

    st.caption(f"{len(entries)} event(s)")

    _COLORS = {"--green":"#3ecf8e","--red":"#e05c5c","--orange":"#f5a623","--accent":"#5b8dee","--muted":"#6b7280"}

    for i, e in enumerate(entries):
        try:
            dt = datetime.fromisoformat(e["ts"])
            ts_disp = dt.strftime("%b %d, %Y  %H:%M")
            rel     = _rel_time(dt)
        except Exception:
            ts_disp = e["ts"]
            rel     = ""

        dot    = _COLORS.get(e["color"], "#6b7280")
        is_last = (i == len(entries) - 1)
        spine  = ('<div style="width:2px;flex:1;min-height:10px;background:var(--border);margin-top:3px;"></div>'
                  if not is_last else "")
        detail_html = (
            f'<div style="font-size:.8rem;color:var(--muted);margin-bottom:.2rem;line-height:1.45;">'
            f'{html_lib.escape(e["detail"])}</div>'
            if e.get("detail") else ""
        )
        st.markdown(
            f'''<div style="display:flex;gap:.85rem;margin-bottom:0;">
  <div style="display:flex;flex-direction:column;align-items:center;width:36px;flex-shrink:0;">
    <div style="width:36px;height:36px;border-radius:50%;background:{dot}18;border:2px solid {dot}55;
      display:flex;align-items:center;justify-content:center;font-size:.95rem;">{e["icon"]}</div>
    {spine}
  </div>
  <div style="flex:1;background:var(--surface);border:1px solid var(--border);
    border-radius:8px;padding:.65rem 1rem;margin-bottom:.55rem;">
    <div style="display:flex;align-items:flex-start;justify-content:space-between;
      gap:.5rem;flex-wrap:wrap;margin-bottom:.2rem;">
      <span style="font-weight:700;font-size:.86rem;color:var(--text);line-height:1.4;">{html_lib.escape(e["title"])}</span>
      <span class="badge {e["tag_cls"]}" style="white-space:nowrap;flex-shrink:0;">{html_lib.escape(e["tag"])}</span>
    </div>
    {detail_html}
    <div style="font-family:var(--mono);font-size:.67rem;color:var(--muted);letter-spacing:.03em;">
      🕐 {ts_disp}{"&nbsp;&nbsp;·&nbsp;&nbsp;" + rel if rel else ""}
    </div>
  </div>
</div>''',
            unsafe_allow_html=True,
        )


# ═════════════════════════════════════════════════════════════════════════════
#  MAIN
# ═════════════════════════════════════════════════════════════════════════════

def main():
    app  = get_app()
    inject_reminder_system(app)   # popup overlay + SW + polling JS
    page = render_sidebar(app)

    if   "Send"        in page: page_send(app)
    elif "Inbox"       in page: page_inbox(app)
    elif "Outbox"      in page: page_outbox(app)
    elif "Receipt Log" in page: page_receipt_log(app)
    elif "Settings"    in page: page_settings(app)
    elif "Activity"    in page: page_logs(app)


if __name__ == "__main__":
    main()