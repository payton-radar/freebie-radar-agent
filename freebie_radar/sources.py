"""Public freebie sources. Read-only, low-frequency, no login, no scraping
of pages that forbid it — these are public JSON endpoints the providers
expose for exactly this kind of read:

- Epic Games Store free-games promotions feed (weekly free games)
- OpenRouter public model catalog (models priced at $0)
- GamerPower public giveaways API (game/loot giveaways)

Plus optional Tavily connector search for fresh offers (unverified).
Every fetch failure is reported, never papered over with invented data.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from .connectors import USER_AGENT, ConnectorLayer
from .models import Deal, classify_text, parse_worth

EPIC_URL = ("https://store-site-backend-static-ipv4.ak.epicgames.com/"
            "freeGamesPromotions?locale=en-US&country=US&allowCountries=US")
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
GAMERPOWER_URL = "https://www.gamerpower.com/api/giveaways?platform=pc&type=game"

# Polite pacing between source fetches.
FETCH_DELAY_SECONDS = 1.0


def fetch_json(url: str, timeout: float = 20.0):
    request = urllib.request.Request(url)
    request.add_header("User-Agent", USER_AGENT)
    request.add_header("Accept", "application/json")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def fetch_epic_free_games() -> list[Deal]:
    payload = fetch_json(EPIC_URL)
    elements = (payload.get("data", {}).get("Catalog", {})
                .get("searchStore", {}).get("elements", []))
    deals = []
    for element in elements:
        promotions = (element.get("promotions") or {}).get("promotionalOffers") or []
        offers = [o for group in promotions for o in group.get("promotionalOffers", [])]
        # Only currently-free (100% off) promotions count as free to claim.
        free_offers = [o for o in offers
                       if (o.get("discountSetting") or {}).get("discountPercentage") == 0]
        if not free_offers:
            continue
        slug = ""
        mappings = element.get("offerMappings") or element.get("catalogNs", {}).get("mappings") or []
        if mappings:
            slug = mappings[0].get("pageSlug", "")
        slug = slug or element.get("productSlug") or ""
        url = f"https://store.epicgames.com/en-US/p/{slug}" if slug else \
            "https://store.epicgames.com/en-US/free-games"
        price = ((element.get("price") or {}).get("totalPrice") or {})
        worth = (price.get("fmtPrice") or {}).get("originalPrice", "")
        deals.append(Deal(
            title=element.get("title", "Epic free game"),
            url=url,
            source="Epic Games Store",
            category="limited_time_free",
            description=(element.get("description") or "")[:300],
            worth=worth,
            worth_value=parse_worth(worth),
            ends_at=free_offers[0].get("endDate", ""),
            verified=True,
        ))
    return deals


def fetch_openrouter_free_models(limit: int = 12) -> list[Deal]:
    payload = fetch_json(OPENROUTER_MODELS_URL)
    deals = []
    for model in payload.get("data", []):
        pricing = model.get("pricing") or {}
        try:
            prompt = float(pricing.get("prompt", "1"))
            completion = float(pricing.get("completion", "1"))
        except (TypeError, ValueError):
            continue
        if prompt != 0.0 or completion != 0.0:
            continue
        model_id = model.get("id", "")
        deals.append(Deal(
            title=f"{model.get('name', model_id)} — free on OpenRouter",
            url=f"https://openrouter.ai/{model_id}",
            source="OpenRouter catalog",
            category="free_quota",
            description=(model.get("description") or "")[:300],
            worth="$0 / token (rate limits apply)",
            worth_value=0.0,
            ends_at="",  # catalog states no end date; do not invent one
            verified=True,
        ))
        if len(deals) >= limit:
            break
    return deals


def fetch_gamerpower_giveaways(limit: int = 15) -> list[Deal]:
    payload = fetch_json(GAMERPOWER_URL)
    if not isinstance(payload, list):
        return []
    deals = []
    for item in payload[:limit]:
        worth = item.get("worth", "") or ""
        if worth.upper() in ("N/A", ""):
            worth = ""
        deals.append(Deal(
            title=item.get("title", "Giveaway"),
            url=item.get("open_giveaway_url") or item.get("gamerpower_url", ""),
            source="GamerPower",
            category="limited_time_free",
            description=(item.get("description") or "")[:300],
            worth=worth,
            worth_value=parse_worth(worth),
            ends_at=item.get("end_date", "") if item.get("end_date") != "N/A" else "",
            verified=True,
        ))
    return deals


TAVILY_QUERIES = [
    "free game claim this week Epic GOG giveaway",
    "free AI credits tokens developer offer sign up",
    "free software license giveaway limited time",
]


def fetch_tavily_discoveries(connectors: ConnectorLayer) -> list[Deal]:
    """Fresh offers via the Tavily connector. Always unverified: a search
    snippet is a lead, not a confirmed offer."""
    deals = []
    for query in TAVILY_QUERIES:
        for result in connectors.tavily_search(query, max_results=5):
            title = (result.get("title") or "").strip()
            url = (result.get("url") or "").strip()
            if not title or not url:
                continue
            snippet = (result.get("content") or "")[:300]
            deals.append(Deal(
                title=title,
                url=url,
                source="Tavily search (connector)",
                category=classify_text(title, snippet),
                description=snippet,
                worth="",       # search snippets don't verify prices
                ends_at="",     # ...or deadlines
                verified=False,
            ))
    return deals


def fetch_github_free_tools(connectors: ConnectorLayer) -> list[Deal]:
    """Popular free/open-source tools via the GitHub connector gateway.
    Verified: data comes straight from the GitHub API."""
    deals = []
    seen = set()
    for query in ("topic:free-tools stars:>3000",
                  "topic:free-ai stars:>3000"):
        for repo in connectors.github_search_repositories(query, per_page=6):
            url = repo.get("html_url", "")
            if not url or url in seen:
                continue
            seen.add(url)
            stars = repo.get("stargazers_count", 0)
            deals.append(Deal(
                title=f"{repo.get('full_name', 'GitHub repo')} — free open-source tool",
                url=url,
                source="GitHub search (connector)",
                category="permanent_free",
                description=(repo.get("description") or "")[:300],
                worth=f"Free (open source, {stars:,} stars)",
                worth_value=0.0,
                ends_at="",
                verified=True,
            ))
    return deals


PUBLIC_SOURCES = [
    ("Epic Games Store", fetch_epic_free_games),
    ("OpenRouter catalog", fetch_openrouter_free_models),
    ("GamerPower", fetch_gamerpower_giveaways),
]


def run_scan(connectors: ConnectorLayer) -> tuple[list[Deal], list[dict]]:
    """One patrol: public sources + connector search if connected.

    Returns (deals, per-source report). A failing source is reported with
    its error and contributes zero deals — never fabricated ones.
    """
    deals: list[Deal] = []
    report: list[dict] = []
    for name, fetcher in PUBLIC_SOURCES:
        try:
            found = fetcher()
            deals.extend(found)
            report.append({"source": name, "ok": True, "found": len(found)})
        except Exception as exc:  # network, HTTP, parse — report honestly
            report.append({"source": name, "ok": False, "found": 0,
                           "error": f"{type(exc).__name__}: {exc}"})
        time.sleep(FETCH_DELAY_SECONDS)
    if connectors.github.connected:
        try:
            found = fetch_github_free_tools(connectors)
            deals.extend(found)
            report.append({"source": "GitHub search (connector)",
                           "ok": True, "found": len(found)})
        except Exception as exc:
            report.append({"source": "GitHub search (connector)",
                           "ok": False, "found": 0, "error": str(exc)})
    else:
        report.append({
            "source": "GitHub search (connector)", "ok": False, "found": 0,
            "error": f"connector not connected (match={connectors.github.match}); "
                     "GitHub discovery skipped."})
    if connectors.tavily.connected:
        try:
            found = fetch_tavily_discoveries(connectors)
            deals.extend(found)
            report.append({"source": "Tavily search (connector)",
                           "ok": True, "found": len(found)})
        except Exception as exc:
            report.append({"source": "Tavily search (connector)",
                           "ok": False, "found": 0, "error": str(exc)})
    else:
        report.append({
            "source": "Tavily search (connector)", "ok": False, "found": 0,
            "error": f"connector not connected (match={connectors.tavily.match}); "
                     "search discovery skipped, public sources only."})
    return deals, report
