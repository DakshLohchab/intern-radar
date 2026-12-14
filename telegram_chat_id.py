"""Look up your own Telegram private chat ID locally with Python 3."""

import getpass
import json
import re
import secrets
import sys
import warnings
from urllib.error import URLError
from urllib.request import Request, urlopen


def lookup(token, code):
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
    for update in reversed(updates):
        msg = update.get("message", {})
        chat = msg.get("chat", {})
        if chat.get("type") == "private" and msg.get("text", "").strip() == code:
            return chat["id"]
    return None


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
    main()
