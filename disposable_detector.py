"""Disposable Email Detector — Flag throwaway / temp-mail addresses before they pollute your list.

Built on the Tomba /email-verifier API. Usage:

    python disposable_detector.py test@guerrillamail.com
    cat emails.txt | python disposable_detector.py --csv > out.csv
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

import requests


def _load_dotenv() -> "Path | None":
    """Walk up from CWD to the nearest .env and load its KEY=VALUE pairs.

    Already-exported environment variables always win (set-if-absent), so a
    parent .env never clobbers something you set on the command line.
    """
    cwd = Path.cwd().resolve()
    for d in (cwd, *cwd.parents):
        env_path = d / ".env"
        if not env_path.is_file():
            continue
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip()
            if (val.startswith('"') and val.endswith('"')) or (
                val.startswith("'") and val.endswith("'")
            ):
                val = val[1:-1]
            os.environ.setdefault(key, val)
        return env_path
    return None


API_BASE = "https://api.tomba.io/v1"
DEFAULT_RPS = 5
VERSION = "0.1.0"
USER_AGENT = "disposable-email-detector/" + VERSION + " (+https://github.com/tomba-io)"


class TombaError(RuntimeError):
    """Base error for anything that goes wrong talking to Tomba."""


class TombaAuthError(TombaError):
    """Missing or rejected credentials."""


class TombaAPIError(TombaError):
    """Non-2xx / malformed response from the API."""


@dataclass(frozen=True)
class Credentials:
    key: str
    secret: str

    @classmethod
    def from_env(cls) -> "Credentials":
        _load_dotenv()
        key = os.environ.get("TOMBA_KEY", "").strip()
        secret = os.environ.get("TOMBA_SECRET", "").strip()
        if not key or not secret:
            raise TombaAuthError(
                "TOMBA_KEY and TOMBA_SECRET must be set in your environment "
                "or a .env file (searched from the current directory up). "
                "Get a free key at https://app.tomba.io"
            )
        return cls(key=key, secret=secret)


class TombaClient:
    """Thin /email-verifier client: one Session, one built-in throttle."""

    def __init__(self, creds: Credentials, rps: float = DEFAULT_RPS) -> None:
        self._min_interval = 1.0 / rps if rps > 0 else 0.0
        self._last_call = 0.0
        self._session = requests.Session()
        self._session.headers.update(
            {
                "X-Tomba-Key": creds.key,
                "X-Tomba-Secret": creds.secret,
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            }
        )

    def _throttle(self) -> None:
        if self._min_interval <= 0:
            return
        wait = self._min_interval - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()

    def verify(self, email: str) -> dict:
        """Return the `data.email` object for one address (raw API fields)."""
        self._throttle()
        url = f"{API_BASE}/email-verifier/{email}"
        resp = self._session.get(url, timeout=30)
        if resp.status_code == 401:
            raise TombaAuthError("Invalid TOMBA_KEY / TOMBA_SECRET (401)")
        if resp.status_code == 429:
            raise TombaAPIError("Tomba rate limit hit (429). Lower --rps or upgrade.")
        if resp.status_code >= 400:
            raise TombaAPIError(f"{resp.status_code} {resp.text[:200]}")
        try:
            payload = resp.json()
        except ValueError as exc:
            raise TombaAPIError(f"Non-JSON response: {exc}") from exc
        return ((payload.get("data") or {}).get("email")) or {}


def local_part(email: str) -> str:
    return email.rsplit("@", 1)[0].lower() if "@" in email else email.lower()


def domain_part(email: str) -> str:
    return email.rsplit("@", 1)[1].lower() if "@" in email else ""


def _deliverability(record: dict) -> dict:
    """The common subset of verifier fields every repo echoes back."""
    return {
        "result": record.get("result", ""),
        "score": record.get("score"),
        "status": record.get("status", ""),
        "smtp_provider": record.get("smtp_provider"),
    }


# --- repo-specific classifier -------------------------------------------------
# Curated blocklist of throwaway / temp-mail domains. Not exhaustive — the API's
# `disposable` flag is used as a second signal, since neither source is complete.
DISPOSABLE_DOMAINS = {
    "mailinator.com", "guerrillamail.com", "guerrillamailblock.com", "sharklasers.com",
    "grr.la", "spam4.me", "10minutemail.com", "10minutemail.net", "tempmail.com",
    "temp-mail.org", "tempmailo.com", "throwawaymail.com", "yopmail.com", "yopmail.net",
    "getnada.com", "nada.email", "trashmail.com", "trashmail.de", "maildrop.cc",
    "dispostable.com", "fakeinbox.com", "fakemailgenerator.com", "mailnesia.com",
    "mintemail.com", "mohmal.com", "mailcatch.com", "emailondeck.com", "33mail.com",
    "mailsac.com", "maileater.com", "spamgourmet.com", "harakirimail.com", "inboxbear.com",
    "tempr.email", "discard.email", "tmpmail.org", "burnermail.io", "mailpoof.com",
    "moakt.com", "luxusmail.org", "vomoto.com", "tempinbox.com", "spambox.us",
}


def classify(email: str, record: dict, offline: bool = False) -> dict:
    domain = domain_part(email)
    in_blocklist = domain in DISPOSABLE_DOMAINS
    api_flag = bool(record.get("disposable")) if record else None
    disposable = in_blocklist or bool(api_flag)
    out = {
        "email": email,
        "domain": domain,
        "disposable": disposable,
        "matched_blocklist": in_blocklist,
        "api_disposable_flag": api_flag,
    }
    if record:
        out.update(_deliverability(record))
    return out
# -----------------------------------------------------------------------------


def check_email(
    email: str,
    *,
    client: "TombaClient | None" = None,
    offline: bool = False,
) -> dict:
    """Classify one address, optionally enriched with a live verifier call."""
    email = email.strip()
    record: dict = {}
    if not offline:
        client = client or TombaClient(Credentials.from_env())
        try:
            record = client.verify(email)
        except TombaError as exc:
            return {"email": email, "error": str(exc)}
    return classify(email, record, offline=offline)


def check_many(
    emails: Iterable[str],
    *,
    offline: bool = False,
    rps: float = DEFAULT_RPS,
) -> Iterator[dict]:
    client = None if offline else TombaClient(Credentials.from_env(), rps=rps)
    for raw in emails:
        email = raw.strip()
        if not email:
            continue
        yield check_email(email, client=client, offline=offline)


def _read_stdin() -> list[str]:
    if sys.stdin.isatty():
        return []
    return [line for line in (l.strip() for l in sys.stdin) if line]


def _to_csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in fields})
    return buf.getvalue()


def main(argv: "list[str] | None" = None) -> int:
    parser = argparse.ArgumentParser(prog="disposable-email-detector", description="Flag throwaway / temp-mail addresses before they pollute your list.")
    parser.add_argument(
        "emails",
        nargs="*",
        help="Email addresses to check. Reads stdin (one per line) if empty.",
    )
    parser.add_argument("--csv", action="store_true", help="Output CSV instead of JSON.")
    parser.add_argument("--offline", action="store_true", help="Classify locally without calling the Tomba API.")
    parser.add_argument(
        "--rps",
        type=float,
        default=float(os.environ.get("TOMBA_RPS", DEFAULT_RPS)),
        help="Max requests/sec when calling the API (default 5).",
    )
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)

    emails = args.emails or _read_stdin()
    if not emails:
        parser.error("provide at least one email address (arg or stdin)")

    offline = args.offline
    try:
        rows = list(check_many(emails, offline=offline, rps=args.rps))
    except TombaAuthError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except TombaError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.csv:
        sys.stdout.write(_to_csv(rows))
    else:
        json.dump(rows, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
