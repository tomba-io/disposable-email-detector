#!/usr/bin/env bash
# 03 — API flag is false here — the local blocklist is what catches it
# GET /email-verifier/<email>
set -euo pipefail
. "$(dirname "$0")/_lib.sh"

curl -sG 'https://api.tomba.io/v1/email-verifier/test@mailinator.com' \
     -H "X-Tomba-Key: $TOMBA_KEY" \
     -H "X-Tomba-Secret: $TOMBA_SECRET"
