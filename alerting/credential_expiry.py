"""Credential expiry watch — reminds you before a broker/service credential lapses.

Reads ``config/credential_expiry.json`` (expiry DATES only, never secret values)
and reports anything expiring within ``WARN_DAYS``. Run daily by
``.github/workflows/credential-expiry.yml``, which turns the report into a GitHub
issue (GitHub emails you) and, if the repo has Telegram secrets, a Telegram ping.

    python -m alerting.credential_expiry [--report expiry_report.md]

Outputs (for the workflow, via ``$GITHUB_OUTPUT`` when set):
  due=true|false   — something is within WARN_DAYS or already expired
  ping=true|false  — today is a reminder milestone (14/7/3/1 days) or overdue
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import date
from pathlib import Path

REGISTRY = Path(__file__).resolve().parents[1] / "config" / "credential_expiry.json"
WARN_DAYS = 14
PING_DAYS = (14, 7, 3, 1)


def load_registry(path: Path = REGISTRY) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["credentials"]


def check(entries: list[dict], today: date) -> tuple[list[dict], list[str]]:
    """Return (due entries with ``days_left`` added, names with no date set).

    Fails loud on a malformed date so a typo can't silently disable a reminder.
    """
    due, untracked = [], []
    for e in entries:
        if not e.get("expires"):
            untracked.append(e["name"])
            continue
        days_left = (date.fromisoformat(e["expires"]) - today).days
        if days_left <= WARN_DAYS:
            due.append({**e, "days_left": days_left})
    due.sort(key=lambda e: e["days_left"])
    return due, untracked


def should_ping(due: list[dict]) -> bool:
    return any(e["days_left"] in PING_DAYS or e["days_left"] <= 0 for e in due)


def format_report(due: list[dict], untracked: list[str], today: date) -> str:
    lines = [f"Credential expiry check — {today.isoformat()}", ""]
    for e in due:
        d = e["days_left"]
        when = f"EXPIRED {-d} day(s) ago" if d < 0 else "expires TODAY" if d == 0 else f"expires in {d} day(s)"
        lines.append(f"- {e['name']}: {when} ({e['expires']})")
        lines.append(f"  Renew: {e['renew']}")
    if not due:
        lines.append(f"Nothing expires in the next {WARN_DAYS} days.")
    if untracked:
        lines += ["", "No expiry date set (not tracked): " + "; ".join(untracked)]
    lines += ["", "After renewing, update `expires` in config/credential_expiry.json and push."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--report", help="also write the report to this file")
    ap.add_argument("--no-telegram", action="store_true")
    args = ap.parse_args(argv)

    today = date.today()
    due, untracked = check(load_registry(), today)
    ping = should_ping(due)
    report = format_report(due, untracked, today)
    print(report)

    if args.report:
        Path(args.report).write_text(report, encoding="utf-8")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"due={str(bool(due)).lower()}\nping={str(ping).lower()}\n")
    if ping and not args.no_telegram:
        from alerting.notify import notify_safe  # best-effort; no-op without config

        if not notify_safe("🔑 " + report):
            print("(Telegram not sent — not configured or unreachable)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
