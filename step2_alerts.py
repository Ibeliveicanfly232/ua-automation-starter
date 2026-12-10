#!/usr/bin/env python3
"""Step 2. Check the report against the thresholds and send a daily message.

The script watches, a human decides. A message goes out every day, even when
everything is fine: if the channel is silent, the script is broken.

    python3 step2_alerts.py
    python3 step2_alerts.py --no-send   # print only
"""
import argparse
import sys
from pathlib import Path

import config
from ua.checks import build_alert_message
from ua.env import load_env
from ua.metrics import read_report
from ua.notify import notify

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="Check the report and send alerts.")
    parser.add_argument("--report", default=str(ROOT / "data" / "report.csv"), help="CSV written by step 1")
    parser.add_argument("--no-send", action="store_true", help="print the message, do not send it")
    args = parser.parse_args()

    load_env(ROOT / ".env")
    if not Path(args.report).exists():
        sys.exit("No report at %s. Run step1_report.py first." % args.report)
    rows = read_report(args.report)
    if not rows:
        sys.exit("The report is empty. Run step1_report.py first.")

    text, alerts = build_alert_message(rows, config)
    print(text)
    print()
    if args.no_send:
        print("Alerts: %d. Not sent (--no-send)." % alerts)
        return
    delivered = notify(text)
    if delivered:
        print("Alerts: %d. Sent to: %s." % (alerts, ", ".join(delivered)))
    else:
        print("Alerts: %d. Printed only: set TELEGRAM_* or SLACK_WEBHOOK_URL in .env to receive them." % alerts)


if __name__ == "__main__":
    main()
