/**
 * Office Reminder System — Service Worker
 * Handles background push notifications so reminders fire even when the tab is closed.
 * Place this file at: static/sw.js
 * Streamlit serves it via: st.components.v1.html or a custom route.
 */

const CACHE_NAME = 'office-reminder-v1';
const POLL_INTERVAL_MS = 8000; // poll every 8s when page is hidden/closed
let pollTimer = null;
let lastSeenId = 0;

// ── Install & activate ────────────────────────────────────────────────────────
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));

// ── Message from page ─────────────────────────────────────────────────────────
self.addEventListener('message', event => {
  const { type, payload } = event.data || {};

  if (type === 'SET_LAST_SEEN') {
    lastSeenId = payload.lastSeenId || 0;
  }

  if (type === 'START_POLL') {
    const { port, lastSeen } = payload;
    lastSeenId = lastSeen || lastSeenId;
    startPolling(port);
  }

  if (type === 'STOP_POLL') {
    stopPolling();
  }

  if (type === 'SNOOZE') {
    // Page is alive and handled snooze — nothing extra needed
  }
});

// ── Push event (if server sends Web Push) ─────────────────────────────────────
self.addEventListener('push', event => {
  if (!event.data) return;
  const data = event.data.json();
  showReminderNotification(data);
});

// ── Notification click ────────────────────────────────────────────────────────
self.addEventListener('notificationclick', event => {
  event.notification.close();
  const action  = event.action;
  const data    = event.notification.data || {};

  if (action === 'snooze5' || action === 'snooze15' || action === 'snooze30') {
    const mins = parseInt(action.replace('snooze', ''), 10);
    handleSnooze(data.localId, mins);
    return;
  }

  // Default click → open/focus inbox tab
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(clients => {
      // Find an existing window
      for (const client of clients) {
        if (client.url.includes('localhost') || client.url.includes('127.0.0.1')) {
          client.focus();
          client.postMessage({ type: 'OPEN_INBOX', localId: data.localId });
          return;
        }
      }
      // Open a new window pointed at the app
      return self.clients.openWindow(data.appUrl || '/');
    })
  );
});

// ── Polling (when page is hidden or closed) ───────────────────────────────────
function startPolling(port) {
  stopPolling();
  pollTimer = setInterval(() => checkForReminders(port), POLL_INTERVAL_MS);
}

function stopPolling() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
}

async function checkForReminders(port) {
  try {
    const url = `http://127.0.0.1:${port}/api/pending?after=${lastSeenId}`;
    const res  = await fetch(url, { cache: 'no-store' });
    if (!res.ok) return;
    const reminders = await res.json();
    for (const r of reminders) {
      if (r.id > lastSeenId) lastSeenId = r.id;
      showReminderNotification(r);
    }
  } catch (_) {
    // Server offline or page just opened — silently ignore
  }
}

// ── Show notification ─────────────────────────────────────────────────────────
function showReminderNotification(r) {
  const opts = {
    body:    r.message || 'You have a new reminder.',
    icon:    '/favicon.ico',
    badge:   '/favicon.ico',
    tag:     `reminder-${r.id}`,          // deduplicates per reminder
    renotify: true,
    requireInteraction: true,             // stays until dismissed
    vibrate: [200, 100, 200],
    data: {
      localId: r.id,
      appUrl:  r.appUrl || 'http://127.0.0.1:8501',
    },
    actions: [
      { action: 'snooze5',  title: '💤 5 min'  },
      { action: 'snooze15', title: '💤 15 min' },
      { action: 'snooze30', title: '💤 30 min' },
    ],
  };
  self.registration.showNotification(
    `📬 Reminder from ${r.sender_id || r.sender_ip || 'Unknown'}`,
    opts
  );
}

// ── Snooze via API ────────────────────────────────────────────────────────────
async function handleSnooze(localId, minutes) {
  try {
    await fetch(`http://127.0.0.1:5000/api/snooze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: localId, minutes }),
    });
  } catch (_) {}
}