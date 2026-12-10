"""Thin Meta Marketing API client: read insights, list active ads, pause an ad.

Only the standard library is used. The access token is sent as a request
parameter and is never included in error messages.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

GRAPH_URL = "https://graph.facebook.com"

INSIGHT_FIELDS = [
    "campaign_id",
    "campaign_name",
    "adset_id",
    "adset_name",
    "ad_id",
    "ad_name",
    "spend",
    "impressions",
    "inline_link_clicks",
    "actions",
]

# Error codes Meta returns for throttling and temporary failures.
RETRYABLE_CODES = {1, 2, 4, 17, 341, 613, 80000, 80004}


class MetaError(RuntimeError):
    """A Meta API call failed. The message is safe to print."""


def _error_details(http_error):
    try:
        body = json.loads(http_error.read().decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}
    error = body.get("error")
    return error if isinstance(error, dict) else {}


class MetaClient:
    def __init__(self, access_token, ad_account_id, api_version="", timeout=60):
        if not access_token:
            raise MetaError("META_ACCESS_TOKEN is not set (see .env.example)")
        if not ad_account_id:
            raise MetaError("META_AD_ACCOUNT_ID is not set (see .env.example)")
        account = str(ad_account_id).strip()
        self.account = account if account.startswith("act_") else "act_" + account
        self._token = access_token.strip()
        version = (api_version or "").strip().strip("/")
        self._base = GRAPH_URL + ("/" + version if version else "")
        self._timeout = timeout

    def _request(self, method, path, params=None, retries=3):
        payload = dict(params or {})
        payload["access_token"] = self._token
        encoded = urllib.parse.urlencode(payload)
        url = self._base + path
        for attempt in range(retries + 1):
            if method == "GET":
                request = urllib.request.Request(url + "?" + encoded)
            else:
                request = urllib.request.Request(url, data=encoded.encode("utf-8"), method=method)
            try:
                with urllib.request.urlopen(request, timeout=self._timeout) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                details = _error_details(error)
                retryable = error.code >= 500 or details.get("code") in RETRYABLE_CODES
                if retryable and attempt < retries:
                    time.sleep(5 * 2 ** attempt)
                    continue
                message = details.get("message") or error.reason
                raise MetaError(
                    "Meta API error (HTTP %s, code %s): %s" % (error.code, details.get("code", "-"), message)
                ) from None
            except urllib.error.URLError as error:
                if attempt < retries:
                    time.sleep(5 * 2 ** attempt)
                    continue
                raise MetaError("Network error: %s" % error.reason) from None

    def _paginate(self, path, params):
        params = dict(params)
        while True:
            page = self._request("GET", path, params)
            for item in page.get("data", []):
                yield item
            paging = page.get("paging") or {}
            after = (paging.get("cursors") or {}).get("after")
            if not paging.get("next") or not after:
                break
            params["after"] = after

    def get_insights(self, since, until):
        """Yield one row per ad per day between `since` and `until` (YYYY-MM-DD, inclusive)."""
        params = {
            "level": "ad",
            "fields": ",".join(INSIGHT_FIELDS),
            "time_range": json.dumps({"since": since, "until": until}),
            "time_increment": "1",
            "limit": "500",
        }
        return self._paginate("/%s/insights" % self.account, params)

    def get_active_ad_ids(self):
        """Return the ids of ads that are delivering right now."""
        params = {"fields": "id", "effective_status": json.dumps(["ACTIVE"]), "limit": "500"}
        return {item["id"] for item in self._paginate("/%s/ads" % self.account, params)}

    def pause_ad(self, ad_id):
        """Pause one ad. Needs a token with the ads_management permission."""
        return self._request("POST", "/%s" % ad_id, {"status": "PAUSED"})
