"""The rules: what deserves an alert and what is safe to pause.

Pure functions with no network calls, so they can be tested on a CSV.
`cfg` is the `config` module (or any object with the same attributes).
"""
from dataclasses import dataclass

from ua.metrics import AdStats, aggregate_by_ad, spend_by_date


@dataclass
class Finding:
    ad: AdStats
    rule: str  # short machine name, goes to the action log
    reason: str  # human-readable explanation


def money(value, cfg):
    return "%s%s" % (cfg.CURRENCY, format(value, ",.2f"))


def live_ads(rows):
    """Ads that still had delivery on the latest day of the report.

    Ads that stopped earlier are already off, so no rule should react to them.
    """
    last_date = max(row["date"] for row in rows)
    ads = [ad for ad in aggregate_by_ad(rows).values() if last_date in ad.days]
    return sorted(ads, key=lambda ad: ad.spend, reverse=True)


def account_summary(rows, cfg):
    """Latest day against the average of the days before it."""
    by_date = spend_by_date(rows)
    dates = list(by_date)
    last_spend, last_installs = by_date[dates[-1]]
    previous = [by_date[day][0] for day in dates[:-1]]
    previous_avg = sum(previous) / len(previous) if previous else None
    change = (last_spend - previous_avg) / previous_avg if previous_avg else None
    return {
        "date": dates[-1],
        "days": len(dates),
        "spend": last_spend,
        "installs": last_installs,
        "cpi": last_spend / last_installs if last_installs else None,
        "previous_avg": previous_avg,
        "change": change,
        "spend_alert": change is not None and abs(change) >= cfg.ALERT_SPEND_CHANGE,
    }


def high_cpi_ads(ads, cfg):
    limit = cfg.TARGET_CPI * cfg.ALERT_CPI_RATIO
    findings = []
    for ad in ads:
        if ad.cpi is not None and ad.spend >= cfg.ALERT_MIN_SPEND and ad.cpi > limit:
            reason = "CPI %s, spend %s, %d installs" % (money(ad.cpi, cfg), money(ad.spend, cfg), ad.installs)
            findings.append(Finding(ad, "high_cpi", reason))
    return findings


def zero_install_ads(ads, cfg):
    findings = []
    for ad in ads:
        if ad.installs == 0 and ad.spend >= cfg.ALERT_ZERO_INSTALL_SPEND:
            reason = "%s spent over %d days, 0 installs" % (money(ad.spend, cfg), len(ad.days))
            findings.append(Finding(ad, "zero_installs", reason))
    return findings


def pause_candidates(ads, cfg):
    """Ads the pause rules would turn off, biggest spenders first."""
    tag = cfg.PROTECTED_TAG.lower()
    findings = []
    for ad in ads:
        if tag and tag in ad.ad_name.lower():
            continue  # a human marked this ad as hands-off
        if len(ad.days) < cfg.PAUSE_MIN_DAYS:
            continue  # too fresh: installs may not be attributed yet
        if ad.installs == 0 and ad.spend >= cfg.PAUSE_ZERO_INSTALL_SPEND:
            reason = "0 installs after %s over %d days" % (money(ad.spend, cfg), len(ad.days))
            findings.append(Finding(ad, "zero_installs", reason))
        elif ad.cpi is not None and ad.spend >= cfg.PAUSE_MIN_SPEND and ad.cpi > cfg.TARGET_CPI * cfg.PAUSE_CPI_RATIO:
            reason = "CPI %s is %.1fx the target %s (spend %s)" % (
                money(ad.cpi, cfg),
                ad.cpi / cfg.TARGET_CPI,
                money(cfg.TARGET_CPI, cfg),
                money(ad.spend, cfg),
            )
            findings.append(Finding(ad, "high_cpi", reason))
    return sorted(findings, key=lambda finding: finding.ad.spend, reverse=True)


def build_alert_message(rows, cfg):
    """Return (message text, number of alerts) for the daily check."""
    summary = account_summary(rows, cfg)
    ads = live_ads(rows)
    high_cpi = high_cpi_ads(ads, cfg)
    zero = zero_install_ads(ads, cfg)

    headline = "Spend %s" % money(summary["spend"], cfg)
    if summary["change"] is not None:
        headline += " (%+.0f%% vs the previous %d-day average %s)" % (
            100 * summary["change"],
            summary["days"] - 1,
            money(summary["previous_avg"], cfg),
        )
    headline += " | installs %d" % summary["installs"]
    if summary["cpi"] is not None:
        headline += " | CPI %s" % money(summary["cpi"], cfg)

    lines = ["UA daily check: %s" % summary["date"], headline]
    alerts = 0
    if summary["spend_alert"]:
        alerts += 1
        lines += ["", "[!] Daily spend moved %+.0f%% against the previous average" % (100 * summary["change"])]
    if high_cpi:
        alerts += len(high_cpi)
        lines += ["", "[!] High CPI over the last %d days (target %s):" % (summary["days"], money(cfg.TARGET_CPI, cfg))]
        lines += ["  - %s: %s" % (finding.ad.ad_name, finding.reason) for finding in high_cpi]
    if zero:
        alerts += len(zero)
        lines += ["", "[!] Spending with no installs:"]
        lines += ["  - %s: %s" % (finding.ad.ad_name, finding.reason) for finding in zero]
    if not alerts:
        lines += ["", "All clear: nothing crossed the thresholds."]
    return "\n".join(lines), alerts
