# AGENTS.md

## Project

Subscribeable ICS calendar for Heybox's upcoming game release ranking (`game/get_game_list_v3`, `sort_type=newest`).

- `update.py`: fetch all pages, filter full release dates, incrementally update `releases.ics`.
- `test_update.py`: stdlib unittest suite.
- `releases.ics`: generated calendar, tracked in git; never edit by hand.
- `.github/workflows/update.yml`: runs tests and updates the calendar daily at 00:00 UTC (08:00 Asia/Shanghai).

## Invariants

- `releases.ics` is incremental: existing events must never be removed. Currently fetched events are refreshed in place by stable UID; events no longer returned by the API stay untouched.
- Only games with a full calendar date are included. Year-only, quarter-only, and TBA dates are skipped.
- Events include a plain-text description, HTML `X-ALT-DESC`, and an `IMAGE` property for clients that support card rendering.
- Use Python stdlib only; no runtime dependencies.
- Keep `releases.ics` CRLF via `.gitattributes`.

## Signing

Requests are signed locally per call by `sign_path` in `update.py` (`hkey` from `_time`, random `nonce`, and normalized path). No cookie or static token is required. If the API starts rejecting requests, check whether Heybox changed the signing algorithm or required query parameters, then update `sign_path` / `QUERY`.

## Verify

```sh
python3 -m unittest -q
python3 update.py
```
