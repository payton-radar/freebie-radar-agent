"""The agent brain: patrol, dedupe, rank, brief.

Summary strategy, in order:
1. OpenRouter connector (LLM) — if connected. Facts-only prompt.
2. Deterministic rules summary — always available, clearly labelled.
The briefing always states which path produced it. No fake AI, ever.
"""

from __future__ import annotations

import json
import threading

from .connectors import ConnectorLayer
from .models import CATEGORIES, Deal
from .sources import run_scan
from .store import Store, utcnow_iso


class FreebieRadarAgent:
    def __init__(self, store: Store | None = None,
                 connectors: ConnectorLayer | None = None):
        self.store = store or Store()
        self.connectors = connectors or ConnectorLayer()
        self._scan_lock = threading.Lock()

    def scan(self) -> dict:
        """Run one patrol. Safe to call from scheduler or HTTP handler."""
        if not self._scan_lock.acquire(blocking=False):
            return {"ok": False, "error": "A scan is already running."}
        try:
            started = utcnow_iso()
            deals, report = run_scan(self.connectors)
            new_count = self.store.upsert_deals(deals)
            top = self.store.list_deals(limit=10)
            summary, via = self._summarise(top, report, new_count)
            self.store.record_scan(started, len(deals), new_count,
                                   json.dumps(report), summary, via)
            return {
                "ok": True,
                "started_at": started,
                "found": len(deals),
                "new_deals": new_count,
                "report": report,
                "summary": summary,
                "summary_via": via,
                "connectors": self.connectors.status(),
            }
        finally:
            self._scan_lock.release()

    def _summarise(self, top: list[Deal], report: list[dict],
                   new_count: int) -> tuple[str, str]:
        facts = self._facts(top, report, new_count)
        if self.connectors.openrouter.connected:
            try:
                text = self.connectors.openrouter_summary(facts)
                if text:
                    return text, "OpenRouter connector (LLM)"
            except Exception as exc:
                fallback = self._rules_summary(top, report, new_count)
                return (f"{fallback}\n\n(OpenRouter connector call failed: "
                        f"{exc} — showing the rules-based summary instead.)",
                        "rules fallback (connector call failed)")
        return (self._rules_summary(top, report, new_count),
                "rules fallback (no OpenRouter connector connected)")

    @staticmethod
    def _facts(top: list[Deal], report: list[dict], new_count: int) -> str:
        lines = [f"New deals this scan: {new_count}."]
        for entry in report:
            state = f"{entry['found']} found" if entry["ok"] else \
                f"failed: {entry.get('error', 'unknown error')}"
            lines.append(f"Source {entry['source']}: {state}.")
        lines.append("Top deals:")
        for deal in top[:8]:
            bits = [deal.title, CATEGORIES.get(deal.category, deal.category)]
            if deal.worth:
                bits.append(f"worth {deal.worth}")
            if deal.ends_at:
                bits.append(f"ends {deal.ends_at}")
            bits.append("verified" if deal.verified else "UNVERIFIED")
            lines.append("- " + " | ".join(bits))
        if not top:
            lines.append("- (none — radar found nothing claimable)")
        return "\n".join(lines)

    @staticmethod
    def _rules_summary(top: list[Deal], report: list[dict],
                       new_count: int) -> str:
        ok_sources = [r["source"] for r in report if r["ok"]]
        failed = [r for r in report if not r["ok"]]
        if not top:
            text = ("The radar swept and found nothing claimable right now. "
                    "That is a real empty result, not a loading error.")
        else:
            best = top[0]
            text = (f"{new_count} new deal(s) this sweep. Top pick: "
                    f"“{best.title}” ({CATEGORIES.get(best.category, best.category)}"
                    + (f", worth {best.worth}" if best.worth else "")
                    + (f", ends {best.ends_at}" if best.ends_at else "")
                    + ").")
            expiring = [d for d in top if d.ends_at][:3]
            if len(expiring) > 1:
                text += " Also expiring soon: " + ", ".join(
                    d.title for d in expiring[1:]) + "."
        text += f" Sources OK: {', '.join(ok_sources) if ok_sources else 'none'}."
        if failed:
            text += " Not available: " + "; ".join(
                f"{r['source']} ({r.get('error', 'error')})" for r in failed) + "."
        return text

    def status(self) -> dict:
        last = self.store.last_scan()
        return {
            "agent": "Freebie Radar Agent",
            "counts": self.store.counts(),
            "connectors": self.connectors.status(),
            "last_scan": last,
        }
