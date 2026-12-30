"""HTTP briefing page + JSON API. Python standard library only.

The page wears a gloriously ugly holiday sweater (Hack-mas spirit) but
stays readable: strict category badges, verified/unverified labels, real
empty states, and a connector status panel that tells the truth about
whether the GitHub/Tavily/OpenRouter connectors are actually connected.
"""

from __future__ import annotations

import html
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .agent import FreebieRadarAgent
from .models import CATEGORIES

BADGE_COLORS = {
    "permanent_free": "#1d7a3a",
    "limited_time_free": "#b3001b",
    "free_trial": "#8a5a00",
    "free_quota": "#005f8a",
    "paid_deal": "#555555",
    "unverified": "#6b21a8",
}


def render_page(agent: FreebieRadarAgent) -> str:
    status = agent.status()
    deals = agent.store.list_deals(limit=40)
    last = status["last_scan"] or {}
    connectors = status["connectors"]

    def connector_chip(name: str, info: dict) -> str:
        if info["connected"]:
            label, cls = f"{name}: connected via Sprites gateway", "ok"
        else:
            label, cls = f"{name}: {info['match']} — fallback active", "warn"
        return f'<span class="chip {cls}">{html.escape(label)}</span>'

    cards = []
    for deal in deals:
        badge = CATEGORIES.get(deal.category, deal.category)
        color = BADGE_COLORS.get(deal.category, "#333")
        verified = ('<span class="verified">✓ verified at source</span>'
                    if deal.verified else
                    '<span class="unverified">⚠ unverified lead</span>')
        meta = [html.escape(deal.source)]
        if deal.worth:
            meta.append(f"Worth: {html.escape(deal.worth)}")
        if deal.ends_at:
            meta.append(f"Ends: {html.escape(deal.ends_at)}")
        cards.append(f"""
        <article class="card">
          <div class="card-top">
            <span class="badge" style="background:{color}">{html.escape(badge)}</span>
            {verified}
          </div>
          <h3><a href="{html.escape(deal.url)}" target="_blank" rel="noopener noreferrer">{html.escape(deal.title)}</a></h3>
          <p>{html.escape(deal.description)}</p>
          <div class="meta">{' · '.join(meta)}</div>
        </article>""")

    if not cards:
        cards_html = """
        <div class="empty">
          <h3>Nothing on the radar yet 🎄</h3>
          <p>The agent has not found any claimable freebies, or no scan has
          run yet. This is a real empty state — no placeholder deals.
          Press “Run a sweep” to patrol the sources now.</p>
        </div>"""
    else:
        cards_html = "\n".join(cards)

    summary = html.escape(last.get("summary") or
                          "No briefing yet — run the first sweep.")
    summary_via = html.escape(last.get("summary_via") or "—")
    last_scan_at = html.escape(last.get("finished_at") or "never")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Freebie Radar Agent 羊毛雷达</title>
<style>
  body {{ margin:0; font-family: Georgia, 'Times New Roman', serif; color:#1c1c1c;
    background:
      repeating-linear-gradient(45deg,#7a0c1a 0 28px,#0e5a2a 28px 56px,
        #f4e3c1 56px 64px,#123a6d 64px 92px,#f4e3c1 92px 100px); }}
  .wrap {{ max-width: 960px; margin: 0 auto; padding: 24px 16px 64px; }}
  header, .panel {{ background:#fffdf4; border:4px dashed #b3001b;
    border-radius:18px; padding:20px 24px; margin-bottom:20px;
    box-shadow: 0 6px 0 rgba(0,0,0,.25); }}
  h1 {{ margin:0 0 4px; font-size:2rem; }}
  .sub {{ color:#444; margin:0 0 12px; }}
  .chip {{ display:inline-block; padding:4px 10px; border-radius:999px;
    font-size:.85rem; margin:2px 4px 2px 0; border:2px solid #333; }}
  .chip.ok {{ background:#c9f2d4; }} .chip.warn {{ background:#ffe9a8; }}
  button {{ font:inherit; font-weight:bold; cursor:pointer; background:#b3001b;
    color:#fff; border:3px solid #5c000e; border-radius:12px; padding:10px 18px; }}
  button:disabled {{ opacity:.55; cursor:wait; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:16px; }}
  .card {{ background:#ffffff; border:3px solid #0e5a2a; border-radius:14px; padding:16px; }}
  .card h3 {{ margin:8px 0 6px; font-size:1.05rem; }}
  .card p {{ margin:0 0 10px; color:#333; font-size:.92rem; }}
  .badge {{ color:#fff; padding:2px 9px; border-radius:999px; font-size:.78rem;
    font-weight:bold; }}
  .verified {{ color:#1d7a3a; font-size:.82rem; font-weight:bold; }}
  .unverified {{ color:#6b21a8; font-size:.82rem; font-weight:bold; }}
  .meta {{ font-size:.85rem; color:#555; }}
  .empty {{ background:#fffdf4; border:4px dotted #123a6d; border-radius:18px;
    padding:28px; text-align:center; }}
  footer {{ color:#fffdf4; text-align:center; font-size:.9rem;
    text-shadow:0 1px 2px #000; }}
  a {{ color:#123a6d; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>🧶 Freebie Radar Agent <span lang="zh">羊毛雷达</span></h1>
    <p class="sub">A personal agent living on a Fly.io Sprite, wearing its
    ugliest sweater, patrolling the internet for genuinely free things —
    and labelling every claim honestly.</p>
    <div>
      {connector_chip("GitHub connector", connectors["github"])}
      {connector_chip("Tavily search connector", connectors["tavily"])}
      {connector_chip("OpenRouter LLM connector", connectors["openrouter"])}
    </div>
    <p class="sub">API keys never enter the Sprite: connector calls go
    through the Sprites gateway, which attaches the credential.</p>
    <button id="scan" onclick="runScan()">▶ Run a sweep now 立即巡检</button>
    <span id="scan-status" class="sub"></span>
  </header>

  <section class="panel">
    <h2>📋 Latest briefing</h2>
    <p>{summary}</p>
    <p class="meta">Summary via: {summary_via} · Last scan: {last_scan_at} ·
    Deals tracked: {status["counts"]["deals"]} ·
    Scans run: {status["counts"]["scans"]}</p>
  </section>

  <main class="grid">{cards_html}</main>

  <footer>
    <p>Built for Fly.io Hack-mas 2026 · Categories are strict:
    permanently free ≠ limited-time free ≠ free trial ≠ free quota ≠
    paid deal. Unverified leads are labelled, never dressed up as facts.</p>
  </footer>
</div>
<script>
async function runScan() {{
  const btn = document.getElementById('scan');
  const note = document.getElementById('scan-status');
  btn.disabled = true; note.textContent = ' Sweeping sources…';
  try {{
    const res = await fetch('/api/scan', {{method: 'POST'}});
    const data = await res.json();
    note.textContent = data.ok
      ? ` Found ${{data.found}} (${{data.new_deals}} new). Reloading…`
      : ' ' + (data.error || 'Scan failed.');
    if (data.ok) setTimeout(() => location.reload(), 900);
  }} catch (err) {{
    note.textContent = ' Scan request failed: ' + err;
  }} finally {{ btn.disabled = false; }}
}}
</script>
</body>
</html>"""


def make_handler(agent: FreebieRadarAgent):
    class Handler(BaseHTTPRequestHandler):
        server_version = "FreebieRadar/1.0"

        def log_message(self, fmt, *args):  # keep Sprite logs readable
            print(f"{self.address_string()} {fmt % args}", flush=True)

        def _send(self, code: int, body: bytes, content_type: str):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, payload: dict):
            self._send(code, json.dumps(payload, ensure_ascii=False).encode(),
                       "application/json; charset=utf-8")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, render_page(agent).encode(),
                           "text/html; charset=utf-8")
            elif self.path == "/api/deals":
                deals = agent.store.list_deals(limit=60)
                self._json(200, {"deals": [d.to_dict() for d in deals]})
            elif self.path == "/api/status":
                self._json(200, agent.status())
            elif self.path == "/healthz":
                self._json(200, {"ok": True})
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/api/scan":
                self._json(404, {"error": "not found"})
                return
            token = os.environ.get("RADAR_TOKEN", "")
            if token and self.headers.get("X-Radar-Token") != token:
                self._json(401, {"error": "missing or wrong X-Radar-Token"})
                return
            result = agent.scan()
            self._json(200 if result.get("ok") else 409, result)

    return Handler


def serve(agent: FreebieRadarAgent, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("0.0.0.0", port), make_handler(agent))
    print(f"Freebie Radar briefing on http://0.0.0.0:{port}/", flush=True)
    return server
