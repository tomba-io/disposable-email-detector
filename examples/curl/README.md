# Tomba `/email-verifier` — curl example library

Every script is a single runnable bash file that calls the live Tomba API for **disposable email detector**. The matching `*.output.json` next to each script is the **real captured response**, so you can see the exact fields without spending a credit.

## Running

```bash
# creds load automatically by walking up to the nearest .env
./01-*.sh | jq .
```

## Index

| # | Script | What it shows | Output |
|---|--------|---------------|--------|
| 01 | [01-disposable-hit.sh](./01-disposable-hit.sh) | A known temp-mail domain — `disposable: true` | [json](./01-disposable-hit.output.json) |
| 02 | [02-not-disposable.sh](./02-not-disposable.sh) | A real corporate address — `disposable: false` | [json](./02-not-disposable.output.json) |
| 03 | [03-api-missed.sh](./03-api-missed.sh) | API flag is false here — the local blocklist is what catches it | [json](./03-api-missed.output.json) |
