#!/usr/bin/env bash
# 02 — A real corporate address — `disposable: false`
# GET /email-verifier/<email>
set -euo pipefail
. "$(dirname "$0")/_lib.sh"

curl -sG 'https://api.tomba.io/v1/email-verifier/b.mohamed@tomba.io' \
     -H "X-Tomba-Key: $TOMBA_KEY" \
     -H "X-Tomba-Secret: $TOMBA_SECRET"
