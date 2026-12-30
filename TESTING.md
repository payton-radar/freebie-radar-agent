# Testing — local verification (2026-12-30, Beijing)

Environment: local Linux, Python 3.12.3, **not** a Sprite (no
`sprite-env`, no connector gateway) — so connector paths exercised the
honest fallback, exactly as designed. Connector calls against a real
gateway still need verification on the Sprite after deployment.

## Unit tests

`python3 -m unittest discover -s tests -v` → **6 tests, all passed**:

- Strict classification (trial / quota / paid deal / limited-time /
  unverified keyword rules)
- Expired deals sink below everything in ranking
- SQLite dedupe by canonical URL (utm parameters stripped; re-scan
  refreshes instead of duplicating)
- **Gateway calls send no `Authorization` header** (asserted against a
  local recording HTTP server standing in for the gateway)
- Unconnected connector refuses the call; summary falls back to rules
  and labels itself `rules fallback`

## Live patrol against real public sources

`python3 app.py scan` (real network fetches, 2026-12-30 10:30 Beijing):

| Source | Result |
|---|---|
| Epic Games Store free-games feed | ✅ 1 deal — *The Survivalists*, limited-time free, worth $24.99 as stated by the feed, ends 2026-12-30 |
| OpenRouter public model catalog | ✅ 12 models priced $0 (free quota, no end date stated → none shown) |
| GamerPower giveaways API | ✅ 15 giveaways with source-stated worth/deadlines |
| Tavily search (connector) | ⚠️ skipped — `match=unavailable` locally (no Sprite); reported in the scan report, zero deals contributed, nothing fabricated |

Total: **28 found, 28 new**. Briefing produced by the labelled rules
fallback. A second immediate scan found the same 28 with **0 new**,
confirming dedupe.

## Briefing page + API

Served locally on port 18099 (`SCAN_ON_START=0`):

- `GET /healthz` → `{"ok": true}`
- `GET /api/status` → counts (28 deals), connector status
  (`unavailable` + plain-language next step), last scan + briefing
- `GET /` → HTTP 200, ~24 KB ugly-sweater page: connector chips show
  "fallback active", briefing panel shows the rules-fallback summary,
  deal cards render with category badges and verified labels
  (e.g. *The Survivalists (Epic Games) Giveaway*, worth $24.99,
  ends 2026-12-30 23:59 as stated by GamerPower)
- `POST /api/scan` → HTTP 200, fresh patrol, 28 found / 0 new

## Not yet verified (needs the Sprite)

- `sprite-env connectors find tavily|openrouter` returning
  `match: connected` with a real gateway URL
- Tavily `POST /search` and OpenRouter `POST /chat/completions`
  through the Sprites gateway (paths follow each provider's API as
  exposed by the connector; if the connector's `usage_snippet` shows a
  different path prefix, adjust the two path strings in
  `freebie_radar/connectors.py`)
- Sprite service registration + public URL via
  `scripts/deploy-sprite.sh`
