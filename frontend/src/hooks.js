import React from 'react';

// Runtime-config aware API base.
// Try window.__API_BASE (set by runtime config or by fetching /config.json),
// fall back to build-time env VITE_API_BASE, then localhost.
export function getApiBase() {
  if (typeof window !== 'undefined') {
    if (window.__API_BASE) return window.__API_BASE;
    // Prefer build/runtime override (VITE_API_BASE) when present so the
    // frontend can be pointed at a reserved ngrok domain via .env.local.
    if (import.meta?.env?.VITE_API_BASE) return import.meta.env.VITE_API_BASE.replace(/\/$/, '');
    // Single-tunnel mode: use page origin when no runtime/build override present
    if (window.location && window.location.origin) return window.location.origin;
  }
  return import.meta.env.VITE_API_BASE || 'http://localhost:8000';
}

// Attempt to fetch a runtime config file at /config.json and populate window.__API_BASE.
(async function tryLoadRuntimeConfig(){
  if (typeof window === 'undefined') return;
  // If a value is already present (e.g. injected by orchestrator), keep it.
  if (window.__API_BASE) return;
  let loaded = false;
  // First attempt: relative to current page origin.
  try {
    const res = await fetch('/config.json', { cache: 'no-store' });
    if (res.ok) {
      const j = await res.json();
      if (j && j.apiBase) {
        window.__API_BASE = j.apiBase;
        loaded = true;
        console.info('Loaded runtime config (relative) apiBase=', window.__API_BASE);
        return;
      }
    }
  } catch (_) {}
  // Fallback: if page origin is a dead/stale tunnel but we have an env base, try absolute fetch there
  if (!loaded && import.meta?.env?.VITE_API_BASE) {
    try {
      const base = import.meta.env.VITE_API_BASE.replace(/\/$/, '');
      const res2 = await fetch(base + '/config.json', { cache: 'no-store' });
      if (res2.ok) {
        const j2 = await res2.json();
        if (j2 && j2.apiBase) {
          window.__API_BASE = j2.apiBase;
          console.info('Loaded runtime config (absolute) apiBase=', window.__API_BASE);
          return;
        }
      }
    } catch (_) {}
  }
})();

export function postJSON(path, body) {
  const base = getApiBase();
  const p = path.startsWith('/') ? path : `/${path}`;
  return fetch(`${base}${p}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  }).then(r => {
    if (!r.ok) throw new Error(`Request failed: ${r.status}`);
    return r.json();
  });
}

export function usePlayerWebSocket(playerId, onMessage) {
  React.useEffect(() => {
    if (!playerId) return;
    let mounted = true;
    let ws = null;
    let reconnectTimer = null;

    function buildWsUrl() {
      try {
        const api = getApiBase().replace(/\/$/, '');
        const proto = api.startsWith('https') ? 'wss' : 'ws';
        const host = api.replace(/^https?:\/\//, '');
        return `${proto}://${host}/ws/player/${playerId}`;
      } catch (e) {
        return getApiBase().replace('http', 'ws') + `/ws/player/${playerId}`;
      }
    }

    function connect() {
      const url = buildWsUrl();
      console.debug('Player WS connecting to', url);
      ws = new WebSocket(url);

      ws.onopen = () => {
        console.debug('Player WS open', url);
      };

      ws.onmessage = (ev) => {
        try { onMessage(JSON.parse(ev.data)); } catch (err) { console.error('WS parse error', err); }
      };

      ws.onclose = (ev) => {
        // ev.code and ev.reason may be 1006/'' when connection closed abnormally
        console.warn('Player WS closed', { code: ev.code, reason: ev.reason, wasClean: ev.wasClean });
        if (!mounted) return;
        // try reconnect after a short delay
        reconnectTimer = setTimeout(() => connect(), 1500);
      };

      ws.onerror = (errEvent) => {
        // errEvent is an Event object; log the event and readyState for more context
        try {
          console.error('Player WS error event', errEvent, { readyState: ws && ws.readyState });
        } catch (e) {
          console.error('Player WS error (logging failure)', e);
        }
        try { ws.close(); } catch (e) {}
      };

      // heartbeat pings
      const interval = setInterval(() => {
        if (ws && ws.readyState === 1) ws.send('ping');
      }, 10000);

      // store cleanup handle on ws so we can clear interval on close
      ws._cleanup = () => { clearInterval(interval); };
    }

    connect();

    return () => {
      mounted = false;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      try { if (ws) { if (ws._cleanup) ws._cleanup(); ws.close(); } } catch {}
    };
  }, [playerId, onMessage]);
}

export function useHostWebSocket(onMessage) {
  React.useEffect(() => {
    let mounted = true;
    let ws = null;
    let reconnectTimer = null;

    function buildWsUrl() {
      try {
        const api = getApiBase().replace(/\/$/, '');
        const proto = api.startsWith('https') ? 'wss' : 'ws';
        const host = api.replace(/^https?:\/\//, '');
        return `${proto}://${host}/ws/host`;
      } catch (e) {
        return getApiBase().replace('http', 'ws') + '/ws/host';
      }
    }

    function connect() {
      const url = buildWsUrl();
      console.debug('Host WS connecting to', url);
      ws = new WebSocket(url);

      ws.onopen = () => {
        console.debug('Host WS open', url);
        try { ws.send('ping'); } catch {}
      };
      ws.onmessage = (ev) => { try { onMessage(JSON.parse(ev.data)); } catch (err) { console.error('WS parse error', err); } };
      ws.onclose = (ev) => {
        console.warn('Host WS closed', { code: ev.code, reason: ev.reason, wasClean: ev.wasClean });
        if (!mounted) return;
        reconnectTimer = setTimeout(() => connect(), 1500);
      };
      ws.onerror = (errEvent) => {
        try { console.error('Host WS error event', errEvent, { readyState: ws && ws.readyState }); } catch (e) { console.error('Host WS error logging failed', e); }
        try { ws.close(); } catch {};
      };

      const interval = setInterval(() => { if (ws && ws.readyState === 1) ws.send('ping'); }, 10000);
      ws._cleanup = () => { clearInterval(interval); };
    }

    connect();

    return () => { mounted = false; if (reconnectTimer) clearTimeout(reconnectTimer); try { if (ws) { if (ws._cleanup) ws._cleanup(); ws.close(); } } catch {} };
  }, [onMessage]);
}
