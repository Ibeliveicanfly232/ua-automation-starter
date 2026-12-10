"""Send a text message to Telegram and/or Slack, whichever is configured in the environment."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

TELEGRAM_LIMIT = 4000  # Telegram rejects messages longer than 4096 characters


def _post(request):
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def send_telegram(token, chat_id, text):
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text[:TELEGRAM_LIMIT]}).encode("utf-8")
    _post(urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % token, data=data))


def send_slack(webhook_url, text):
    body = json.dumps({"text": text}).encode("utf-8")
    _post(urllib.request.Request(webhook_url, data=body, headers={"Content-Type": "application/json"}))


def notify(text):
    """Deliver `text` to every configured channel. Returns the names of channels that worked."""
    channels = []
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if token and chat_id:
        channels.append(("telegram", lambda: send_telegram(token, chat_id, text)))
    webhook_url = os.environ.get("SLACK_WEBHOOK_URL", "")
    if webhook_url:
        channels.append(("slack", lambda: send_slack(webhook_url, text)))

    delivered = []
    for name, send in channels:
        try:
            send()
            delivered.append(name)
        except urllib.error.HTTPError as error:
            # The URLs contain secrets, so only the status code is printed.
            print("Warning: %s notification failed with HTTP %s" % (name, error.code))
        except urllib.error.URLError as error:
            print("Warning: %s notification failed: %s" % (name, error.reason))
    return delivered
