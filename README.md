# Disposable Email Detector

> Flag throwaway / temp-mail addresses before they pollute your list — a tiny Python CLI that checks each address against a curated blocklist of disposable domains **and** Tomba's `disposable` flag via the [Tomba](https://tomba.io) `/email-verifier` API.

`disposable-email-detector` is a tiny, dependency-light Python CLI built on the
[Tomba](https://tomba.io) [`/email-verifier`](https://docs.tomba.io/) API.
Checks each address against a curated blocklist of throwaway domains **and** Tomba's `disposable` flag, then (online) returns deliverability too.

![hero](docs/hero.png)

## Why

Disposable addresses (`mailinator.com`, `guerrillamail.com`, 10-minute inboxes) inflate signups, wreck your sender reputation, and never convert. Catch them at capture time instead of after the bounce.

## Install

```bash
git clone https://github.com/tomba-io/disposable-email-detector.git
cd disposable-email-detector
pip install -r requirements.txt
cp .env.example .env        # then paste your Tomba key + secret
```

Get a free key at **[app.tomba.io](https://app.tomba.io)** (50 verifications/month, no card).
The script **auto-loads `.env`** by walking up from wherever you run it — you never
have to `source` it manually.

## Use

```bash
# one address
python disposable_detector.py test@guerrillamail.com

# many at once (positional)
python disposable_detector.py test@guerrillamail.com b.mohamed@tomba.io

# from a file, one per line
cat examples/disposable-detector-emails.txt | python disposable_detector.py

# pretty JSON
python disposable_detector.py test@guerrillamail.com | jq .

# CSV for a spreadsheet
cat examples/disposable-detector-emails.txt | python disposable_detector.py --csv > results.csv

# classify locally, no API call / no key needed
python disposable_detector.py test@guerrillamail.com --offline
```

## How detection works

Two independent signals, OR'd together:

1. **Local blocklist** — a curated set of known temp-mail domains (offline, instant).
2. **Tomba `disposable` flag** — the API's own classification (online).

Either one tripping marks the address disposable. The local list exists because no single source is complete — in testing the API missed `mailinator.com`, the blocklist caught it; the API caught `guerrillamail.com` typo-variants the list didn't.

## Output fields

| Field | Description |
|-------|-------------|
| `disposable` | `true` if either signal fired |
| `matched_blocklist` | address domain is in the local temp-mail list |
| `api_disposable_flag` | Tomba's `disposable` value (null when `--offline`) |
| `result / score` | deliverability verdict (online only) |

```json
[
  {
    "email": "test@guerrillamail.com",
    "domain": "guerrillamail.com",
    "disposable": true,
    "matched_blocklist": true,
    "api_disposable_flag": true,
    "result": "",
    "score": 2,
    "status": "disposable",
    "smtp_provider": null
  },
  {
    "email": "b.mohamed@tomba.io",
    "domain": "tomba.io",
    "disposable": false,
    "matched_blocklist": false,
    "api_disposable_flag": false,
    "result": "deliverable",
    "score": 99,
    "status": "valid",
    "smtp_provider": "Google Workspace"
  }
]
```

## Calling the API directly

Every check is a single GET against `/email-verifier`. See
[`examples/curl/`](./examples/curl) for a runnable library with captured responses.

```bash
curl -sG 'https://api.tomba.io/v1/email-verifier/test@guerrillamail.com' \
     -H "X-Tomba-Key: $TOMBA_KEY" \
     -H "X-Tomba-Secret: $TOMBA_SECRET" | jq .
```

## FAQ

**Does this need an API key?**

Only for deliverability. With `--offline` the blocklist runs with no key and no network call.

**How current is the blocklist?**

It is hand-curated and intentionally small/high-precision. Pair it with the API flag (the default) for breadth.

## License

MIT — see [LICENSE](./LICENSE). Not affiliated with the mailbox providers referenced; all detection is heuristic plus the Tomba API.
