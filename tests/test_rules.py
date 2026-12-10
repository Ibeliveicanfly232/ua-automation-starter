"""Run with: python3 -m unittest discover -s tests -v"""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ua.checks import account_summary, build_alert_message, high_cpi_ads, live_ads, pause_candidates, zero_install_ads  # noqa: E402
from ua.metrics import aggregate_by_ad, count_installs, row_from_insight  # noqa: E402

# Fixed thresholds, so editing config.py never breaks the tests.
CFG = SimpleNamespace(
    TARGET_CPI=2.00,
    CURRENCY="$",
    ALERT_MIN_SPEND=20.0,
    ALERT_CPI_RATIO=1.3,
    ALERT_ZERO_INSTALL_SPEND=10.0,
    ALERT_SPEND_CHANGE=0.5,
    PAUSE_ZERO_INSTALL_SPEND=15.0,
    PAUSE_CPI_RATIO=2.0,
    PAUSE_MIN_SPEND=30.0,
    PAUSE_MIN_DAYS=2,
    MAX_PAUSES_PER_RUN=5,
    PROTECTED_TAG="[keep]",
)


def sample_rows():
    items = json.loads((ROOT / "sample_data" / "insights_sample.json").read_text(encoding="utf-8"))["data"]
    return [row_from_insight(item, ["mobile_app_install"]) for item in items]


def names(findings):
    return {finding.ad.ad_name for finding in findings}


class MetricsTest(unittest.TestCase):
    def test_install_types_are_not_added_together(self):
        actions = [
            {"action_type": "omni_app_install", "value": "12"},
            {"action_type": "mobile_app_install", "value": "10"},
        ]
        self.assertEqual(count_installs(actions, ["mobile_app_install", "omni_app_install"]), 10)
        self.assertEqual(count_installs(None, ["mobile_app_install"]), 0)

    def test_row_handles_missing_fields(self):
        row = row_from_insight({"ad_id": "1", "spend": "3.50", "date_start": "2026-12-09"}, ["mobile_app_install"])
        self.assertEqual((row["spend"], row["impressions"], row["clicks"], row["installs"]), (3.5, 0, 0, 0))

    def test_aggregate_sums_days(self):
        ad = next(ad for ad in aggregate_by_ad(sample_rows()).values() if ad.ad_name == "playable_merge_v2")
        self.assertEqual(len(ad.days), 7)
        self.assertEqual(ad.installs, 55)
        self.assertAlmostEqual(ad.cpi, ad.spend / 55)


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.rows = sample_rows()
        self.ads = live_ads(self.rows)

    def test_stopped_ads_are_ignored(self):
        self.assertNotIn("static_old_v1", {ad.ad_name for ad in self.ads})

    def test_alerts(self):
        self.assertEqual(
            names(high_cpi_ads(self.ads, CFG)),
            {"playable_merge_v2", "[keep] brand_video_v1", "video_asmr_v2"},
        )
        self.assertEqual(names(zero_install_ads(self.ads, CFG)), {"static_offer_v5"})

    def test_pause_candidates(self):
        findings = pause_candidates(self.ads, CFG)
        # Protected, too fresh, and merely-above-target ads stay on.
        self.assertEqual(names(findings), {"playable_merge_v2", "static_offer_v5"})
        self.assertEqual(findings[0].ad.ad_name, "playable_merge_v2")  # biggest spender first
        self.assertEqual({finding.rule for finding in findings}, {"high_cpi", "zero_installs"})

    def test_spend_spike(self):
        summary = account_summary(self.rows, CFG)
        self.assertEqual(summary["date"], "2026-12-09")
        self.assertTrue(summary["spend_alert"])
        self.assertGreater(summary["change"], 0.5)

    def test_message_counts_alerts(self):
        text, alerts = build_alert_message(self.rows, CFG)
        self.assertEqual(alerts, 5)  # spend spike + 3 high CPI + 1 zero installs
        self.assertIn("static_offer_v5", text)

    def test_single_day_report_has_no_spend_alert(self):
        rows = [row for row in self.rows if row["date"] == "2026-12-09"]
        summary = account_summary(rows, CFG)
        self.assertIsNone(summary["change"])
        self.assertFalse(summary["spend_alert"])


if __name__ == "__main__":
    unittest.main()
