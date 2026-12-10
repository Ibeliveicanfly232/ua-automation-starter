#!/usr/bin/env python3
"""Step 1. Pull daily ad-level stats from Meta into one CSV.

    python3 step1_report.py --sample    # bundled fake data, no token needed
    python3 step1_report.py             # your ad account (see .env.example)
"""
import argparse
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import config
from ua.env import load_env
from ua.meta import MetaClient, MetaError
from ua.metrics import aggregate_by_ad, row_from_insight, write_report

ROOT = Path(__file__).resolve().parent
SAMPLE_FILE = ROOT / "sample_data" / "insights_sample.json"


def fetch_sample():
    return json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))["data"]


def fetch_live(days):
    until = date.today() - timedelta(days=1)  # yesterday is the last full day
    since = until - timedelta(days=days - 1)
    client = MetaClient(
        os.environ.get("META_ACCESS_TOKEN", ""),
        os.environ.get("META_AD_ACCOUNT_ID", ""),
        os.environ.get("META_API_VERSION", ""),
    )
    return list(client.get_insights(since.isoformat(), until.isoformat()))


def print_summary(rows, out_path):
    ads = sorted(aggregate_by_ad(rows).values(), key=lambda ad: ad.spend, reverse=True)
    dates = sorted({row["date"] for row in rows})
    spend = sum(ad.spend for ad in ads)
    installs = sum(ad.installs for ad in ads)
    cpi = "%s%.2f" % (config.CURRENCY, spend / installs) if installs else "n/a"

    shown_path = os.path.relpath(out_path)
    print("Report: %s .. %s, %d ads, %d rows -> %s" % (dates[0], dates[-1], len(ads), len(rows), shown_path))
    print("Total: spend %s%s | installs %d | CPI %s" % (config.CURRENCY, format(spend, ",.2f"), installs, cpi))
    print()
    print("%-32s %10s %9s %8s %7s" % ("Top ads by spend", "spend", "installs", "CPI", "CTR"))
    for ad in ads[:10]:
        ad_cpi = "%.2f" % ad.cpi if ad.cpi is not None else "n/a"
        print("%-32s %10.2f %9d %8s %6.2f%%" % (ad.ad_name[:32], ad.spend, ad.installs, ad_cpi, ad.ctr))


def main():
    parser = argparse.ArgumentParser(description="Pull daily ad-level stats into one CSV.")
    parser.add_argument("--sample", action="store_true", help="use the bundled fake data instead of the API")
    parser.add_argument("--days", type=int, default=config.LOOKBACK_DAYS, help="full days to pull, ending yesterday")
    parser.add_argument("--out", default=str(ROOT / "data" / "report.csv"), help="where to write the CSV")
    args = parser.parse_args()

    load_env(ROOT / ".env")
    try:
        items = fetch_sample() if args.sample else fetch_live(args.days)
    except MetaError as error:
        sys.exit("%s\nNo token yet? Try: python3 step1_report.py --sample" % error)

    rows = [row_from_insight(item, config.INSTALL_ACTION_TYPES) for item in items]
    rows.sort(key=lambda row: (row["date"], row["campaign_name"], row["ad_name"]))
    if not rows:
        sys.exit("The API returned no rows for this period. Nothing was written.")

    write_report(rows, args.out)
    print_summary(rows, args.out)


if __name__ == "__main__":
    main()
