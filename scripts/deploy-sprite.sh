#!/usr/bin/env bash
# Deploy Freebie Radar Agent to a Fly.io Sprite.
#
# Prerequisites (done by a human, once):
#   1. Fly.io account + flyctl >= 0.5.34, logged in (`fly auth login`).
#   2. In the Fly dashboard: organization -> Connectors -> Add connection
#      -> Tavily and/or OpenRouter (managed connectors need no key from
#      you; BYOK keys are stored by Fly, never on the Sprite).
#   3. On each connector's detail page, Access Configuration: grant this
#      Sprite (by name prefix or label) and Save. Connectors are
#      deny-by-default.
#
# Usage: ./scripts/deploy-sprite.sh <org-slug> [sprite-name]
set -euo pipefail

ORG="${1:?usage: deploy-sprite.sh <org-slug> [sprite-name]}"
SPRITE="${2:-freebie-radar}"
APP_DIR="/home/sprite/freebie-radar-agent"

echo "==> Creating Sprite '$SPRITE' in org '$ORG' (skips if it exists)"
fly sprites create "$SPRITE" -o "$ORG" --skip-console --idle-timeout 10m || true

echo "==> Copying code into the Sprite"
fly sprites exec -s "$SPRITE" -o "$ORG" -- mkdir -p "$APP_DIR"
tar -czf - --exclude='*.db' --exclude='__pycache__' . \
  | fly sprites exec -s "$SPRITE" -o "$ORG" -- tar -xzf - -C "$APP_DIR"

echo "==> Verifying connectors from inside the Sprite"
fly sprites exec -s "$SPRITE" -o "$ORG" -- sprite-env connectors find tavily || true
fly sprites exec -s "$SPRITE" -o "$ORG" -- sprite-env connectors find openrouter || true

echo "==> Registering the briefing service on port 8080"
fly sprites exec -s "$SPRITE" -o "$ORG" -- bash -lc \
  "sprite-env service register http --port 8080 -- bash -lc \"cd $APP_DIR && exec python3 app.py\""

echo "==> Sprite URL:"
fly sprites url -o "$ORG" "$SPRITE"
echo "Open it, press 'Run a sweep now', and check the connector chips say 'connected'."
