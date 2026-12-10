#!/usr/bin/env python3
"""Step 3. Pause ads that burn budget. Dry-run unless you pass --apply.

    python3 step3_rules.py            # dry-run: shows what would be paused
    python3 step3_rules.py --apply    # really pauses ads in your account

Guardrails: ads tagged with PROTECTED_TAG are skipped, fresh ads are skipped,
at most MAX_PAUSES_PER_RUN ads are paused per run, every decision is logged.
"""
import argparse
import csv
import os
import sys
from datetime import datetime
from pathlib import Path

import config
from ua.checks import live_ads, pause_candidates
from ua.env import load_env
from ua.meta import MetaClient, MetaError
from ua.metrics import read_report
from ua.notify import notify

ROOT = Path(__file__).resolve().parent
LOG_COLUMNS = ["time", "mode", "ad_id", "ad_name", "campaign_name", "rule", "reason", "result"]


def append_log(path, entries):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=LOG_COLUMNS)
        if is_new:
            writer.writeheader()
        writer.writerows(entries)


def main():
    parser = argparse.ArgumentParser(description="Pause ads that match the rules in config.py.")
    parser.add_argument("--report", default=str(ROOT / "data" / "report.csv"), help="CSV written by step 1")
    parser.add_argument("--log", default=str(ROOT / "data" / "actions_log.csv"), help="where decisions are logged")
    parser.add_argument("--apply", action="store_true", help="really pause the ads (default is dry-run)")
    parser.add_argument("--no-send", action="store_true", help="do not send the summary to Telegram/Slack")
    args = parser.parse_args()

    load_env(ROOT / ".env")
    if not Path(args.report).exists():
        sys.exit("No report at %s. Run step1_report.py first." % args.report)
    rows = read_report(args.report)
    if not rows:
        sys.exit("The report is empty. Run step1_report.py first.")

    candidates = pause_candidates(live_ads(rows), config)
    client = None
    if args.apply:
        try:
            client = MetaClient(
                os.environ.get("META_ACCESS_TOKEN", ""),
                os.environ.get("META_AD_ACCOUNT_ID", ""),
                os.environ.get("META_API_VERSION", ""),
            )
            # The report is from yesterday: skip ads somebody has paused since then.
            active = client.get_active_ad_ids()
        except MetaError as error:
            sys.exit(str(error))
        candidates = [finding for finding in candidates if finding.ad.ad_id in active]

    mode = "apply" if args.apply else "dry-run"
    if not candidates:
        print("Nothing to pause (%s)." % mode)
        return

    to_pause = candidates[: config.MAX_PAUSES_PER_RUN]
    over_limit = candidates[config.MAX_PAUSES_PER_RUN :]
    now = datetime.now().isoformat(timespec="seconds")
    entries = []
    lines = []
    for finding in to_pause:
        result = "would pause"
        if client is not None:
            try:
                client.pause_ad(finding.ad.ad_id)
                result = "paused"
            except MetaError as error:
                result = "error: %s" % error
        lines.append("  - %s [%s]: %s -> %s" % (finding.ad.ad_name, finding.ad.campaign_name, finding.reason, result))
        entries.append(
            {
                "time": now,
                "mode": mode,
                "ad_id": finding.ad.ad_id,
                "ad_name": finding.ad.ad_name,
                "campaign_name": finding.ad.campaign_name,
                "rule": finding.rule,
                "reason": finding.reason,
                "result": result,
            }
        )
    for finding in over_limit:
        lines.append("  - %s: %s -> skipped, over the limit of %d per run" % (
            finding.ad.ad_name, finding.reason, config.MAX_PAUSES_PER_RUN))

    title = "UA pause rules (%s)" % ("APPLIED" if args.apply else "DRY-RUN, nothing changed")
    text = "\n".join([title] + lines)
    append_log(args.log, entries)
    print(text)
    print()
    print("Logged to %s" % os.path.relpath(args.log))
    if not args.apply:
        print("Happy with the list? Run again with --apply to pause these ads.")
    if not args.no_send:
        delivered = notify(text)
        if delivered:
            print("Sent to: %s." % ", ".join(delivered))


if __name__ == "__main__":
    main()
