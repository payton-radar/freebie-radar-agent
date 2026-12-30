"""Sprites connector layer — the Hack-mas requirement.

A Sprites connector lets this agent call a third-party API while the API key
stays *outside* the Sprite. The agent discovers connectors at runtime:

    sprite-env connectors find <provider>

    (No --json flag: sprite-env rejects it. The find command prints JSON
    by default.)

If `match` is `connected`, it calls `connector.gateway_base_url + path`
with **no Authorization header** — the Sprites gateway identifies the
calling Sprite, checks the connector access policy, and attaches the
stored credential itself. This code never reads, stores, or sends a
provider API key. There is deliberately no code path that could.

Connectors are used, any of which satisfies the requirement:

- GitHub (OAuth): search for popular free/open-source tools through the
  gateway; the OAuth token stays outside the Sprite.
- Tavily (web search): discover fresh freebie offers beyond the built-in
  public sources. Results are labelled *unverified* until confirmed.
- OpenRouter (LLM): write the daily briefing summary from the deals the
  radar actually found. The prompt forbids inventing offers.

Honest degradation: outside a Sprite there is no `sprite-env` and no
gateway, so discovery reports `unavailable` and the agent falls back to a
deterministic rules-based summary, clearly labelled as such in the UI and
API. It never pretends a connector call succeeded.

For local testing against a gateway-shaped endpoint, set
GATEWAY_GITHUB_URL / GATEWAY_TAVILY_URL / GATEWAY_OPENROUTER_URL to the
gateway base URL (URL only — still no key).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request

USER_AGENT = "FreebieRadarAgent/1.0 (+https://fly.io/hackmas/)"


class ConnectorStatus:
    def __init__(self, provider: str, match: str, gateway_base_url: str = "",
                 next_step: str = ""):
        self.provider = provider
        self.match = match  # connected|restricted|available|none|unavailable
        self.gateway_base_url = gateway_base_url.rstrip("/")
        self.next_step = next_step

    @property
    def connected(self) -> bool:
        return self.match == "connected" and bool(self.gateway_base_url)

    def to_dict(self) -> dict:
        # Never expose the full gateway URL (it contains a connection id).
        return {
            "provider": self.provider,
            "match": self.match,
            "connected": self.connected,
            "next_step": self.next_step,
        }


def _sprite_env_binary() -> str | None:
    for candidate in ("/.sprite/bin/sprite-env", "sprite-env"):
        path = shutil.which(candidate) if "/" not in candidate else (
            candidate if os.path.exists(candidate) else None)
        if path:
            return path
    return None


def discover(provider: str, env_override: str = "") -> ConnectorStatus:
    """Find a connector via env override or `sprite-env connectors find`."""
    override = os.environ.get(env_override, "").strip() if env_override else ""
    if override:
        return ConnectorStatus(provider, "connected", override,
                               "Gateway URL supplied via environment.")
    binary = _sprite_env_binary()
    if not binary:
        return ConnectorStatus(
            provider, "unavailable", "",
            "No sprite-env here (not running on a Sprite); "
            "connector calls are skipped and the rules fallback is used.")
    try:
        proc = subprocess.run(
            [binary, "connectors", "find", provider],
            capture_output=True, text=True, timeout=20)
        payload = json.loads(proc.stdout or "{}")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        return ConnectorStatus(provider, "unavailable", "",
                               f"Connector discovery failed: {exc}")
    connector = payload.get("connector") or {}
    return ConnectorStatus(
        provider,
        payload.get("match", "none"),
        connector.get("gateway_base_url", ""),
        payload.get("next_step", ""),
    )


def gateway_call(status: ConnectorStatus, path: str, payload: dict | None = None,
                 timeout: float = 30.0) -> dict:
    """Call a provider API through the connector gateway.

    No Authorization header is sent — the gateway attaches the credential.
    Raises RuntimeError with a plain-language reason on any failure so the
    caller can fall back honestly.
    """
    if not status.connected:
        raise RuntimeError(
            f"{status.provider} connector is not connected "
            f"(match={status.match}). {status.next_step}".strip())
    url = status.gateway_base_url + path
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    request.add_header("User-Agent", USER_AGENT)
    if data:
        request.add_header("Content-Type", "application/json")
    # Deliberately NO Authorization header. Ever.
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"{status.provider} gateway HTTP {exc.code}: {body}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"{status.provider} gateway call failed: {exc}") from exc


class ConnectorLayer:
    """Discovers and uses the GitHub + Tavily + OpenRouter connectors."""

    def __init__(self) -> None:
        self.github = discover("github", "GATEWAY_GITHUB_URL")
        self.tavily = discover("tavily", "GATEWAY_TAVILY_URL")
        self.openrouter = discover("openrouter", "GATEWAY_OPENROUTER_URL")

    def status(self) -> dict:
        return {
            "github": self.github.to_dict(),
            "tavily": self.tavily.to_dict(),
            "openrouter": self.openrouter.to_dict(),
            "any_connected": (self.github.connected or self.tavily.connected
                              or self.openrouter.connected),
        }

    def github_search_repositories(self, query: str,
                                   per_page: int = 8) -> list[dict]:
        """Search GitHub repositories via the connector gateway (OAuth
        token attached by the gateway, never seen by this code)."""
        from urllib.parse import quote
        result = gateway_call(
            self.github,
            f"/search/repositories?q={quote(query)}"
            f"&sort=stars&order=desc&per_page={per_page}")
        return result.get("items", []) if isinstance(result, dict) else []

    def tavily_search(self, query: str, max_results: int = 8) -> list[dict]:
        """Web-search for fresh offers via the Tavily connector gateway."""
        result = gateway_call(self.tavily, "/search", {
            "query": query,
            "search_depth": "basic",
            "max_results": max_results,
            "include_answer": False,
        })
        return result.get("results", []) if isinstance(result, dict) else []

    def openrouter_summary(self, briefing_facts: str) -> str:
        """Ask an LLM (via the OpenRouter connector) to summarise real finds."""
        model = os.environ.get("OPENROUTER_MODEL", "openai/gpt-4o-mini")
        result = gateway_call(self.openrouter, "/chat/completions", {
            "model": model,
            "max_tokens": 350,
            "messages": [
                {"role": "system", "content": (
                    "You write a short daily freebie briefing. Use ONLY the "
                    "facts provided. Never invent offers, prices, or "
                    "deadlines. If the list is empty, say so plainly. "
                    "Keep it under 120 words, friendly, one emoji maximum.")},
                {"role": "user", "content": briefing_facts},
            ],
        })
        choices = result.get("choices") or []
        if not choices:
            raise RuntimeError("OpenRouter returned no choices.")
        return (choices[0].get("message") or {}).get("content", "").strip()
