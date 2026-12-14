"""Look up your own Telegram private chat ID locally or via a private bot reply."""

import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
import warnings
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def lookup(token, code=None, *, digest=None):
    """Return the ID only for the private chat that sent this one-time code."""
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise ValueError("Expected the bot token from BotFather.")
    request = Request(
        f"https://api.telegram.org/bot{token}/getUpdates",
        data=b'{"timeout":0,"limit":100}',
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=15) as response:
        updates = json.load(response)["result"]
    ids = set()
    for update in reversed(updates):
        msg = update.get("message", {})
        chat = msg.get("chat", {})
        if chat.get("type") != "private":
            continue
        text = msg.get("text", "").strip()
        if digest is None:
            if code and text == code:
                return chat["id"]
            continue
        # On a public runner the original code stays in the Telegram conversation.
        if not re.fullmatch(r"radar-[0-9a-f]{24}", text):
            continue
        if not hmac.compare_digest(hashlib.sha256(text.encode()).hexdigest(), digest):
            continue
        if not 0 <= time.time() - msg.get("date", 0) <= 86400:
            continue
        if chat.get("id") and msg.get("from", {}).get("id") == chat["id"]:
            ids.add(chat["id"])
    return ids.pop() if len(ids) == 1 else None


def reply_privately():
    """Return an ID only to its owner. Never log private data on the runner."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    digest = os.getenv("CODE_SHA256", "").strip()
    if not token:
        sys.exit("Save TELEGRAM_BOT_TOKEN in repository Actions secrets first.")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        sys.exit("Expected a SHA-256 digest.")
    try:
        chat_id = lookup(token, digest=digest)
        if not chat_id:
            sys.exit(
                "No unique recent private pairing message found. Check the code and bot."
            )
        payload = {
            "chat_id": chat_id,
            "text": f"Your Telegram chat ID is <code>{int(chat_id)}</code>. "
            "Copy this number into the TELEGRAM_CHAT_ID repository secret on GitHub.",
            "parse_mode": "HTML",
            "protect_content": True,
        }
        request = Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=15) as response:
            result = json.load(response)
        if not result.get("ok") or result["result"]["chat"]["id"] != chat_id:
            sys.exit("Telegram did not confirm private delivery.")
    except HTTPError as error:
        sys.exit(
            f"Telegram returned HTTP {error.code}. Check the token and any webhook."
        )
    except Exception:
        # Network exceptions can contain the Telegram token in a URL.
        sys.exit("Could not confirm delivery. Check your private chat before retrying.")
    print("Telegram confirmed delivery to the matching private chat.")


def main():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.exit("Run this file in a private, interactive terminal.")
    code = "radar-" + secrets.token_hex(5)
    print("Open your own Telegram bot, press Start and send this exact message:")
    print(code)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass(
                "Then paste the BotFather token here (hidden): "
            ).strip()
        chat_id = lookup(token, code)
    except (EOFError, getpass.GetPassWarning, KeyboardInterrupt):
        sys.exit("A private terminal prompt is required. Setup cancelled.")
    except (OSError, URLError, ValueError, KeyError, TypeError):
        sys.exit(
            "Could not read updates. Check the BotFather token, network and any existing webhook."
        )
    if not chat_id:
        sys.exit(
            "No matching private message found. Run again and send the new code to your bot."
        )
    print("Save this number privately as TELEGRAM_CHAT_ID in GitHub Actions secrets.")
    print(chat_id)


if __name__ == "__main__":
    if sys.argv[1:] == ["--reply-privately"]:
        reply_privately()
    else:
        main()
