"""Data model and honest classification for freebie deals.

The radar never invents prices or deadlines. Every deal carries where it
came from (`source`), whether the source itself verified the offer
(`verified`), and a strict category so that "free" claims are never blurred:

- permanent_free    free forever (e.g. an open-source tool, a free model tier
                    with no stated end)
- limited_time_free free to claim for a window, then yours to keep
                    (e.g. Epic weekly free games)
- free_trial        free for a trial period, then it charges or expires
- free_quota        a free allowance/credit that gets consumed
- paid_deal         discounted but not free
- unverified        found via search; the claim has not been confirmed at
                    the source yet
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

CATEGORIES = {
    "permanent_free": "Permanently free",
    "limited_time_free": "Limited-time free",
    "free_trial": "Free trial",
    "free_quota": "Free quota / credit",
    "paid_deal": "Paid deal (not free)",
    "unverified": "Unverified",
}


@dataclass
class Deal:
    title: str
    url: str
    source: str
    category: str = "unverified"
    description: str = ""
    worth: str = ""               # as stated by the source, never invented
    worth_value: float = 0.0      # numeric parse of `worth`, for sorting only
    ends_at: str = ""             # ISO-8601 as stated by the source, or ""
    verified: bool = False
    first_seen: str = ""
    last_seen: str = ""
    score: float = 0.0

    @property
    def dedupe_key(self) -> str:
        basis = canonical_url(self.url) or normalize_title(self.title)
        return hashlib.sha256(f"{self.source}|{basis}".encode()).hexdigest()[:32]

    def to_dict(self) -> dict:
        data = asdict(self)
        data["category_label"] = CATEGORIES.get(self.category, self.category)
        data["dedupe_key"] = self.dedupe_key
        return data


def canonical_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    url = re.sub(r"[?&](utm_[^=&]+|ref|fbclid|gclid)=[^&]*", "", url)
    url = url.replace("?&", "?").rstrip("?&")
    return url.rstrip("/").lower()


def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def parse_worth(text: str) -> float:
    """Parse a source-stated worth like '$19.99' into a number for sorting."""
    if not text:
        return 0.0
    match = re.search(r"([\d][\d,]*\.?\d*)", text.replace(",", ""))
    if not match:
        return 0.0
    try:
        return float(match.group(1))
    except ValueError:
        return 0.0


def parse_iso(value: str) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    # GamerPower-style "2027-01-05 23:59:00" and date-only values.
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def score_deal(deal: Deal, now: datetime | None = None) -> float:
    """Rank by stated value, urgency and verification. Transparent rules."""
    now = now or datetime.now(timezone.utc)
    score = min(deal.worth_value, 200.0)  # cap so one huge claim can't dominate
    if deal.verified:
        score += 25.0
    if deal.category in ("limited_time_free", "permanent_free"):
        score += 15.0
    elif deal.category == "free_quota":
        score += 8.0
    elif deal.category == "paid_deal":
        score -= 10.0
    ends = parse_iso(deal.ends_at)
    if ends is not None:
        hours_left = (ends - now).total_seconds() / 3600.0
        if hours_left < 0:
            score -= 1000.0  # expired: sink below everything
        elif hours_left <= 24:
            score += 30.0
        elif hours_left <= 72:
            score += 18.0
        elif hours_left <= 24 * 7:
            score += 8.0
    return round(score, 2)


def classify_text(title: str, description: str = "") -> str:
    """Keyword classification for search results. Always stays unverified
    at the deal level; this only guesses the *kind* of offer."""
    text = f"{title} {description}".lower()
    if re.search(r"\bfree trial\b|\btrial\b.*\bdays?\b", text):
        return "free_trial"
    if re.search(r"free credits?|free tokens?|free quota|free tier", text):
        return "free_quota"
    if re.search(r"\d+%\s*off|discount|sale\b|coupon", text):
        return "paid_deal"
    if re.search(r"free (game|to keep|forever)|claim.*free|giveaway", text):
        return "limited_time_free"
    return "unverified"
