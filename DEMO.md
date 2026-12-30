# Demo kit — Freebie Radar Agent

Everything needed to record the demo, post it, and submit. Replace the
`<...>` placeholders with the real Sprite URL / repo link / post link.
Deadline: **midnight PST, Friday Jan 1, 2027** (Beijing Jan 2, 16:00).

## 60-second demo script (screen recording)

1. **(0–8s) The sweater.** Open the Sprite URL. Show the ugly-sweater
   briefing page, connector chips at the top. Say/overlay:
   *"My personal agent lives on a Fly.io Sprite and hunts free stuff."*
2. **(8–20s) The sweep.** Click **▶ Run a sweep now**. Show the
   "Found N (M new)" confirmation, page reloads with fresh deal cards.
3. **(20–35s) Honest labels.** Scroll the cards: point at a
   *Limited-time free* Epic game with its real deadline, a *Free quota*
   OpenRouter model, and (if Tavily is connected) an *⚠ unverified lead*
   from search. Overlay: *"Strict categories. Unverified stays labelled."*
4. **(35–48s) The connector trick.** Show the briefing panel
   ("Summary via: OpenRouter connector (LLM)") and the connector chips
   saying *connected via Sprites gateway*. Overlay:
   *"Tavily + OpenRouter via Sprites connectors — the API keys never
   enter the Sprite. No Authorization header in the code at all."*
5. **(48–60s) Proof + close.** Briefly show `GET /api/status` JSON
   (connector status, scan history) or the terminal line
   `sprite-env connectors find tavily` → `match: connected`.
   End on the page header. Overlay: *"Freebie Radar Agent, built for
   Hack-mas. @flydotio"*

Screenshot fallback (if not recording): ① briefing page top with
connector chips, ② deal cards with category badges, ③ `/api/status`
JSON, ④ `sprite-env connectors find tavily` output showing `connected`
(redact the connection id in the gateway URL if visible).

## Social post (English, tag @flydotio)

> 🧶 Meet Freebie Radar Agent — my personal agent living on a @flydotio
> Sprite in its ugliest sweater, patrolling for genuinely free games,
> AI models and giveaways.
>
> It searches via the Tavily connector and writes its briefing via the
> OpenRouter connector — both through the Sprites gateway, so no API
> key ever enters the Sprite. Strict labels: permanently free ≠ free
> trial ≠ free quota, and unverified leads stay labelled.
>
> Demo: <demo link or video>
> Code: <repo link>
> Built for Hack-mas 🎄

Shorter variant (Bluesky/Reddit title):

> I built a freebie-hunting personal agent on a Fly.io Sprite for
> Hack-mas — Tavily + OpenRouter connectors, zero keys on the Sprite,
> one very ugly sweater. @flydotio

## Submission description (English, 1–2 sentences)

> Freebie Radar Agent is a personal agent that lives on a Fly.io Sprite
> and patrols public sources (Epic free games, OpenRouter's $0 model
> catalog, giveaways) for genuinely free offers, deduping and ranking
> them in SQLite on the Sprite disk. It discovers fresh offers through
> the Tavily Sprites connector and writes its daily briefing through
> the OpenRouter connector — both via the Sprites gateway with no
> Authorization header, so no API key ever enters the Sprite — and it
> strictly labels permanently-free vs limited-time vs trial vs quota
> vs unverified, never inventing prices or deadlines.

## Submission checklist

- [ ] Fly.io account created; Tavily and/or OpenRouter connector added
      and access granted to the Sprite
- [ ] Sprite deployed (`scripts/deploy-sprite.sh`), URL opens, sweep
      works, connector chips say *connected*
- [ ] Code pushed to a public repo (no `.db`, no secrets — none exist)
- [ ] Demo recorded/screenshotted per script above
- [ ] Post published on X / Bluesky / LinkedIn / Reddit tagging
      **@flydotio**
- [ ] Submitted before midnight PST Jan 1: code link + demo link +
      short description above
