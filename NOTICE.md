# Third-party notices

## ThinkDesk and edge-trader-for-schwab (MIT)
Parts of `backend/providers/schwab/` and `backend/auth/schwab_login.py` are adapted from the author's own
ThinkDesk project, which in turn started from **edge-trader-for-schwab** by Tape to Edge
(https://github.com/simonro/edge-trader-for-schwab), used under the MIT License. Adapted files start with a
comment saying so. Changes here: a narrower allowlist (three market-data methods only), neutral data models,
no order, account or streaming code, and no key material in any output.

## Schwabdev (MIT)
Schwab OAuth and REST access use **Schwabdev** by Tyler Bowers (https://github.com/tylerebowers/Schwabdev),
MIT License. It is a dependency (`requirements.txt`), not copied code.

## ib_async (BSD-2-Clause)
IBKR access uses **ib_async** (https://github.com/ib-api-reloaded/ib_async), BSD 2-Clause License. It is a
dependency (`requirements.txt`), not copied code.

## IBM Plex Sans (SIL Open Font License 1.1)
The page embeds the latin subset of **IBM Plex Sans** (Copyright 2017 IBM Corp., Reserved Font Name "Plex"),
obtained from Google Fonts. Licence text: `assets/fonts/OFL.txt`. The font is embedded unmodified apart from
Google's subsetting.

## Not affiliated
This is a personal project. It is not affiliated with, endorsed by or supported by Charles Schwab & Co. or Interactive Brokers.
