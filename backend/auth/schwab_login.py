# Adapted from ThinkDesk (MIT), itself adapted from edge-trader-for-schwab (MIT). See NOTICE.md.
"""Sign in to Schwab. Run it yourself, in a terminal:

    python -m backend.auth.schwab_login            (first time, and about once a week)
    python -m backend.auth.schwab_login --reauth   (force a new sign-in)

Built on schwabdev, which handles Schwab's OAuth flow and token storage. The final check goes through the
read-only allowlist and asks only for the SPX level: it never touches accounts or orders, and it prints no
keys, tokens or account details."""
from __future__ import annotations

import argparse
import os
import sys

from .. import config
from ..providers.schwab import client as schwab


def main() -> None:
    ap = argparse.ArgumentParser(description="Schwab sign-in for the scanner backend")
    ap.add_argument("--reauth", action="store_true", help="force a new sign-in even if the token is still valid")
    args = ap.parse_args()

    config.load_env()
    key, secret = os.environ.get("SCHWAB_APP_KEY"), os.environ.get("SCHWAB_APP_SECRET")
    if not key or not secret:
        sys.exit("SCHWAB_APP_KEY and SCHWAB_APP_SECRET are missing. Copy .env.example to .env and fill them in "
                 "(Schwab developer portal, your app's key and secret).")
    print("\nSchwab sign-in")
    print(f"  token file: {config.tokens_db()}")
    print("  When the browser opens Schwab's page, sign in and approve. The page you land on will not load:")
    print("  that is expected. Copy the whole address from the address bar (it must start with https://)")
    print("  and paste it here within about 30 seconds.\n")

    import schwabdev
    inner = schwabdev.Client(app_key=key, app_secret=secret,
                             callback_url=os.environ.get("SCHWAB_CALLBACK_URL", "https://127.0.0.1"),
                             tokens_db=str(config.tokens_db()))
    if args.reauth:
        inner.update_tokens(force_refresh_token=True)
    checks = schwab.ReadOnlyClient(inner, frozenset({"quotes"}))
    try:
        r = checks.quotes(symbols=["$SPX"], fields="quote")
        r.raise_for_status()
        ok = bool(((r.json() or {}).get("$SPX") or {}).get("quote"))
    except Exception as exc:
        ok = False
        print(f"  [FAIL] SPX quote ({type(exc).__name__})")
    left = schwab.auth_hours_left()
    if ok:
        print(f"  [ OK ] SPX quote. Sign-in lasts about {left / 24:.1f} more days." if left else "  [ OK ] SPX quote.")
        print("  Ready. Start the backend with: python -m backend")
    else:
        sys.exit("  Something failed: check the keys in .env and that your Schwab app has the market data product.")


if __name__ == "__main__":
    main()
