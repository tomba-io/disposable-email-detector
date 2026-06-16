#!/usr/bin/env bash
# 01 — A known temp-mail domain — `disposable: true`
# GET /email-verifier/<email>
set -euo pipefail
. "$(dirname "$0")/_lib.sh"

curl -sG 'https://api.tomba.io/v1/email-verifier/test@guerrillamail.com' \
     -H "X-Tomba-Key: $TOMBA_KEY" \
     -H "X-Tomba-Secret: $TOMBA_SECRET"
