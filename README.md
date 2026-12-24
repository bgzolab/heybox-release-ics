# heybox-release-ics

Subscribable ICS calendar for Heybox's upcoming game release ranking (`get_game_list_v3`, `sort_type=newest`).

Subscribe URL:

```
https://raw.githubusercontent.com/bgzo/heybox-release-ics/main/releases.ics
```

- Only games with a full calendar date (year, month, day) are added; year-only, quarter-only, and TBA entries are skipped.
- Events contain a game cover image, Steam link, plain-text description, and HTML `X-ALT-DESC` for richer client rendering.
- Updates run daily via GitHub Actions.
- `releases.ics` is updated incrementally: historical events are never removed, so history is preserved.

Run locally:

```sh
python3 -m unittest -q
python3 update.py
```
