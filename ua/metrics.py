"""The report format (one CSV row per ad per day) and the metrics built on top of it.

Every step after step 1 reads this CSV, not the API. To add another ad network,
write a fetcher that produces the same columns.
"""
import csv
from dataclasses import dataclass, field
from pathlib import Path

REPORT_COLUMNS = [
    "date",
    "campaign_id",
    "campaign_name",
    "adset_id",
    "adset_name",
    "ad_id",
    "ad_name",
    "spend",
    "impressions",
    "clicks",
    "installs",
]


def _to_float(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _to_int(value):
    return int(_to_float(value))


def count_installs(actions, install_action_types):
    """Pick the install count out of Meta's `actions` list.

    The first action type from `install_action_types` that is present wins,
    so overlapping types are never added together.
    """
    by_type = {action.get("action_type"): action.get("value") for action in actions or []}
    for action_type in install_action_types:
        if action_type in by_type:
            return _to_int(by_type[action_type])
    return 0


def row_from_insight(item, install_action_types):
    """Convert one Meta insights row into a report row. `clicks` means link clicks."""
    return {
        "date": item.get("date_start", ""),
        "campaign_id": item.get("campaign_id", ""),
        "campaign_name": item.get("campaign_name", ""),
        "adset_id": item.get("adset_id", ""),
        "adset_name": item.get("adset_name", ""),
        "ad_id": item.get("ad_id", ""),
        "ad_name": item.get("ad_name", ""),
        "spend": round(_to_float(item.get("spend")), 2),
        "impressions": _to_int(item.get("impressions")),
        "clicks": _to_int(item.get("inline_link_clicks")),
        "installs": count_installs(item.get("actions"), install_action_types),
    }


def write_report(rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REPORT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def read_report(path):
    with Path(path).open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["spend"] = _to_float(row.get("spend"))
        row["impressions"] = _to_int(row.get("impressions"))
        row["clicks"] = _to_int(row.get("clicks"))
        row["installs"] = _to_int(row.get("installs"))
    return rows


@dataclass
class AdStats:
    ad_id: str
    ad_name: str = ""
    campaign_name: str = ""
    adset_name: str = ""
    spend: float = 0.0
    impressions: int = 0
    clicks: int = 0
    installs: int = 0
    days: set = field(default_factory=set)  # dates on which the ad had delivery

    @property
    def cpi(self):
        """Cost per install, or None when there are no installs."""
        return self.spend / self.installs if self.installs else None

    @property
    def ctr(self):
        """Link click-through rate in percent."""
        return 100.0 * self.clicks / self.impressions if self.impressions else 0.0

    @property
    def ipm(self):
        """Installs per 1000 impressions."""
        return 1000.0 * self.installs / self.impressions if self.impressions else 0.0


def aggregate_by_ad(rows):
    """Sum daily rows into one AdStats per ad."""
    ads = {}
    for row in rows:
        ad = ads.get(row["ad_id"])
        if ad is None:
            ad = ads[row["ad_id"]] = AdStats(ad_id=row["ad_id"])
        ad.ad_name = row.get("ad_name", "")
        ad.campaign_name = row.get("campaign_name", "")
        ad.adset_name = row.get("adset_name", "")
        ad.spend += row["spend"]
        ad.impressions += row["impressions"]
        ad.clicks += row["clicks"]
        ad.installs += row["installs"]
        if row["spend"] > 0 or row["impressions"] > 0:
            ad.days.add(row["date"])
    return ads


def spend_by_date(rows):
    """Return {date: (spend, installs)} for the whole account, sorted by date."""
    totals = {}
    for row in rows:
        spend, installs = totals.get(row["date"], (0.0, 0))
        totals[row["date"]] = (spend + row["spend"], installs + row["installs"])
    return dict(sorted(totals.items()))
