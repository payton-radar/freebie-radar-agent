# 🧶 Freebie Radar Agent （羊毛雷达）

A personal agent that **lives on a Fly.io Sprite**, wears a gloriously ugly
holiday sweater, and patrols the internet for genuinely free things:
free games, free AI models, giveaways, free credits. It dedupes what it
finds, ranks it by value and urgency, and serves a briefing page from the
Sprite — while strictly separating *permanently free* from *limited-time
free*, *free trials*, *free quotas*, and *paid deals*, and labelling
unverified leads as unverified. No invented prices, no invented deadlines,
no placeholder deals: an empty radar shows a real empty state.

Built for **Fly.io Hack-mas 2026** (Dec 26, 2026 – Jan 1, 2027) with AI
assistance, as the rules allow.

## The connector requirement (keys stay off the Sprite)

The agent supports **three Sprites connectors**, any of which satisfies
the Hack-mas requirement, and it never holds a credential. The live demo
runs with the **GitHub** connector connected:

| Connector | What it does here |
|---|---|
| **GitHub** (OAuth) | Searches for popular free/open-source tools (`topic:free-tools`, `topic:free-ai`) through the gateway; the OAuth token stays outside the Sprite. |
| **Tavily** (web search) | Discovers fresh freebie offers beyond the built-in public sources. Search results are stored as *unverified leads* — a snippet is not a confirmed offer. |
| **OpenRouter** (LLM) | Writes the daily briefing summary from the deals the radar actually found, under a facts-only prompt that forbids inventing offers. |

How it works, per the [Sprites connectors docs](https://docs.fly.io/sprites/sprites-2/connectors):

1. Inside the Sprite, the agent discovers connectors at runtime:
   `sprite-env connectors find github` (same for `tavily`/`openrouter`;
   it prints JSON by default — do not add `--json`).
2. If `match` is `connected`, it calls
   `connector.gateway_base_url + path` (GitHub `GET /search/repositories`,
   Tavily `POST /search`, OpenRouter `POST /chat/completions`) with
   **no `Authorization` header**.
   The Sprites gateway identifies the calling Sprite, checks the
   connector access policy, and attaches the stored credential itself.
3. If a connector is `available`, `restricted`, or `unavailable`, the UI
   and API say so plainly (including the discovery `next_step`), search
   discovery is skipped, and a deterministic rules-based summary is used
   instead — clearly labelled `rules fallback`. The agent never pretends
   a connector call succeeded.

There is deliberately **no code path that reads a provider API key** —
not from the environment, not from a file. A unit test asserts gateway
calls carry no `Authorization` header.

## Architecture

```
┌──────────────────────────── Fly.io Sprite ────────────────────────────┐
│  app.py (Python 3.11+ standard library only, HTTP on :8080)           │
│    ├─ scheduler: sweep every SCAN_INTERVAL_HOURS (default 12)         │
│    ├─ sources.py   public read-only feeds:                            │
│    │     Epic free-games promotions · OpenRouter $0 model catalog ·   │
│    │     GamerPower giveaways API                                     │
│    ├─ connectors.py  sprite-env discovery → gateway calls (no key)    │
│    │     Tavily search (unverified leads) · OpenRouter briefing       │
│    ├─ store.py     SQLite on the Sprite disk: dedupe + scan history   │
│    └─ server.py    ugly-sweater briefing page + JSON API              │
└───────────────────────────────────────────────────────────────────────┘
```

Ranking is transparent rules, not vibes: stated worth (capped), urgency
from the source-stated deadline, a bonus for source-verified offers and
for truly-free categories, a penalty for paid deals, and expired offers
sink out of sight. Prices and deadlines are shown exactly as the source
stated them, or not at all.

## Run it locally (no Sprite, no keys)

```bash
python3 app.py scan     # one patrol of the public sources + briefing
python3 app.py          # briefing page on http://localhost:8080
python3 app.py status   # connector/agent status as JSON
python3 -m unittest discover -s tests -v
```

Locally there is no `sprite-env`, so connectors report `unavailable`,
Tavily discovery is skipped, and the briefing is the labelled rules
fallback. Everything else — patrol, dedupe, ranking, page — works the
same. To point at a gateway-shaped endpoint explicitly (URL only, still
no key): `GATEWAY_TAVILY_URL=… GATEWAY_OPENROUTER_URL=… python3 app.py`.

## Deploy it on a Sprite

Prerequisites: a Fly.io account, `flyctl` ≥ 0.5.34, and the Tavily and/or
OpenRouter connectors added in the dashboard
(organization → **Connectors** → **Add connection**), with access granted
to this Sprite in each connector's **Access Configuration** (connectors
are deny-by-default).

```bash
fly auth login
./scripts/deploy-sprite.sh <your-org-slug> freebie-radar
fly sprites url -o <your-org-slug> freebie-radar
```

The script creates the Sprite, copies this folder in, verifies connector
discovery from inside the Sprite, registers an `http` service on port
8080 running `python3 app.py`, and prints the Sprite URL. Open it, press
**Run a sweep now**, and check the connector chips say *connected*.

## API

| Route | What |
|---|---|
| `GET /` | Briefing page (ugly sweater included) |
| `GET /api/deals` | Ranked deals as JSON, with category + verified flags |
| `GET /api/status` | Counts, connector status, last scan + briefing |
| `POST /api/scan` | Run a patrol now (set `RADAR_TOKEN` to require an `X-Radar-Token` header before exposing the URL) |
| `GET /healthz` | Liveness |

## Environment

| Variable | Meaning |
|---|---|
| `PORT` | HTTP port (default `8080`) |
| `RADAR_DB` | SQLite path (default `./freebie-radar.db`, persists on the Sprite disk) |
| `SCAN_INTERVAL_HOURS` | Scheduled sweep interval (default `12`, `0` = off) |
| `SCAN_ON_START` | `1` = sweep once at boot (default `1`) |
| `RADAR_TOKEN` | Optional shared secret for `POST /api/scan` |
| `GATEWAY_TAVILY_URL` / `GATEWAY_OPENROUTER_URL` | Explicit gateway base URLs (testing; still no key) |
| `OPENROUTER_MODEL` | Briefing model (default `openai/gpt-4o-mini`) |

## Honesty rules baked in

- Strict categories: permanently free ≠ limited-time free ≠ free trial
  ≠ free quota ≠ paid deal ≠ unverified.
- Search-discovered offers are unverified leads with no price/deadline
  shown until confirmed at the source.
- A failing source is reported with its error and contributes zero
  deals — never fabricated ones.
- The briefing always states whether an LLM wrote it or the rules
  fallback did, and why.
