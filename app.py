#!/usr/bin/env python3
"""Freebie Radar Agent — entry point.

Modes:
    python3 app.py            serve the briefing page + scheduled sweeps
    python3 app.py scan       run one patrol, print the briefing, exit
    python3 app.py status     print connector/agent status as JSON

Environment:
    PORT                  HTTP port (default 8080; Sprite service port)
    RADAR_DB              SQLite path (default ./freebie-radar.db)
    SCAN_INTERVAL_HOURS   scheduled sweep interval (default 12, 0 = off)
    SCAN_ON_START         1 = sweep once at boot (default 1)
    RADAR_TOKEN           if set, POST /api/scan requires X-Radar-Token
    GATEWAY_TAVILY_URL    explicit Tavily gateway base URL (no key!)
    GATEWAY_OPENROUTER_URL explicit OpenRouter gateway base URL (no key!)
    OPENROUTER_MODEL      model for the LLM briefing (default openai/gpt-4o-mini)

No provider API key is read from anywhere. On a Sprite, connectors are
discovered via `sprite-env connectors find <provider>` and called through
the Sprites gateway without an Authorization header.
"""

from __future__ import annotations

import json
import os
import sys
import threading

from freebie_radar.agent import FreebieRadarAgent
from freebie_radar.server import serve


def scheduler(agent: FreebieRadarAgent, interval_hours: float) -> None:
    while True:
        threading.Event().wait(interval_hours * 3600)
        try:
            result = agent.scan()
            print(f"[scheduler] scan ok={result.get('ok')} "
                  f"found={result.get('found')} new={result.get('new_deals')}",
                  flush=True)
        except Exception as exc:  # never let the scheduler thread die
            print(f"[scheduler] scan failed: {exc}", flush=True)


def main(argv: list[str]) -> int:
    agent = FreebieRadarAgent()
    mode = argv[1] if len(argv) > 1 else "serve"

    if mode == "scan":
        result = agent.scan()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    if mode == "status":
        print(json.dumps(agent.status(), ensure_ascii=False, indent=2))
        return 0
    if mode != "serve":
        print(__doc__)
        return 2

    if os.environ.get("SCAN_ON_START", "1") == "1":
        threading.Thread(target=lambda: print(
            f"[boot] initial scan: {agent.scan()}", flush=True),
            daemon=True).start()
    interval = float(os.environ.get("SCAN_INTERVAL_HOURS", "12"))
    if interval > 0:
        threading.Thread(target=scheduler, args=(agent, interval),
                         daemon=True).start()
    port = int(os.environ.get("PORT", "8080"))
    serve(agent, port).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
