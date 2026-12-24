#!/usr/bin/env python3
"""Fetch Heybox upcoming releases and incrementally update an ICS calendar."""

import hashlib
import json
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

API_PATH = "game/get_game_list_v3"
API_URL = f"https://api.xiaoheihe.cn/{API_PATH}/"
ICS_PATH = Path(__file__).with_name("releases.ics")
LIMIT = 30

QUERY = {
    "filter_tag": "all",
    "sort_type": "newest",
    "filter_platform": "all",
    "only_chinese": "0",
    "filter_steam_deck": "all",
    "filter_hot": "hot",
    "filter_version": "all",
    "filter_head": "pc",
    "show_dlc": "0",
    "filter_os": "all",
    "filter_family_share": "all",
    "filter_library": "no",
    "os_type": "web",
    "app": "web",
    "client_type": "web",
    "version": "999.0.4",
    "web_version": "2.5",
    "x_client_type": "web",
    "x_app": "heybox_website",
    "x_os_type": "Windows",
    "device_info": "Chrome",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Referer": "https://www.xiaoheihe.cn/",
}

ALPHABET = "AB45STUVWZEFGJ6CH01D237IXYPQRKLMN89"
EVENT_RE = re.compile(r"BEGIN:VEVENT\r?\n.*?END:VEVENT", re.S)
UID_RE = re.compile(r"^UID:(.+)$", re.M)
CN_DATE_RE = re.compile(r"^(\d{4})年(\d{1,2})月(\d{1,2})日$")
EN_DATE_RE = re.compile(r"^([A-Za-z]{3})[a-z]*\s*(\d{1,2}),\s*(\d{4})$")
MONTHS = {
    name: i
    for i, name in enumerate(
        "jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1
    )
}


def md5(text):
    return hashlib.md5(text.encode()).hexdigest()


def project_chars(value, table):
    return "".join(table[ord(ch) % len(table)] for ch in value)


def interleave(parts):
    out = []
    for i in range(max(map(len, parts))):
        for part in parts:
            if i < len(part):
                out.append(part[i])
    return "".join(out)


def xtime(value):
    return ((value << 1) ^ 0x1B) & 0xFF if value & 0x80 else (value << 1) & 0xFF


def q(value):
    return xtime(value) ^ value


def r(value):
    return q(xtime(value))


def y(value):
    return r(q(xtime(value)))


def g(value):
    return y(value) ^ r(value) ^ q(value)


def mix_columns(a, b, c, d):
    return [
        g(a) ^ y(b) ^ r(c) ^ q(d),
        q(a) ^ g(b) ^ y(c) ^ r(d),
        r(a) ^ q(b) ^ g(c) ^ y(d),
        y(a) ^ r(b) ^ q(c) ^ g(d),
    ]


def sign_path(path, timestamp=None, nonce=None):
    ts = int(time.time() if timestamp is None else timestamp)
    nonce = nonce or md5(f"{ts}{random.random()}").upper()
    normalized = "/" + "/".join(part for part in path.split("/") if part) + "/"
    stem = interleave(
        [
            project_chars(str(ts + 1), ALPHABET[:-2]),
            project_chars(normalized, ALPHABET),
            project_chars(nonce, ALPHABET),
        ]
    )[:20]
    digest = md5(stem)
    tail = [ord(ch) for ch in digest[-6:]]
    checksum = (sum(mix_columns(*tail[:4])) + tail[4] + tail[5]) % 100
    hkey = project_chars(digest[:5], ALPHABET[:-4]) + f"{checksum:02d}"
    return hkey, ts, nonce


def fetch_page(offset):
    hkey, ts, nonce = sign_path(API_PATH)
    params = dict(QUERY, offset=offset, limit=LIMIT, hkey=hkey, _time=ts, nonce=nonce)
    url = API_URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    if data.get("status") != "ok":
        raise RuntimeError(f"API failed: {data.get('msg') or data.get('status')}")
    return data["result"]["games"]


def fetch_all_games():
    games = []
    offset = 0
    while True:
        page = fetch_page(offset)
        games.extend(page)
        if len(page) < LIMIT:
            return games
        offset += LIMIT


def parse_release_date(value):
    text = (value or "").strip()
    match = CN_DATE_RE.match(text)
    if match:
        year, month, day = map(int, match.groups())
    else:
        match = EN_DATE_RE.match(text)
        if not match:
            return None
        month = MONTHS.get(match.group(1).lower())
        if not month:
            return None
        day, year = int(match.group(2)), int(match.group(3))
    try:
        return date(year, month, day)
    except ValueError:
        return None


def escape_ics(value):
    return (
        value.replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def fold_line(line):
    lines, current, limit = [], "", 75
    for ch in line:
        if len((current + ch).encode()) > limit:
            lines.append(current)
            current = " " + ch
            limit = 74
        else:
            current += ch
    lines.append(current)
    return "\r\n".join(lines)


def event_uid(game):
    appid = game.get("steam_appid") or game.get("appid")
    key = str(appid) if appid else md5(game.get("name") or "")[:12]
    return f"heybox-{key}@heybox-release-ics"


def html_escape(value):
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_event(game, dtstamp=None):
    released = parse_release_date(game.get("release_date"))
    if not released:
        return None
    name = game.get("name") or "Untitled"
    appid = game.get("steam_appid") or game.get("appid")
    url = f"https://store.steampowered.com/app/{appid}" if appid else ""
    image = game.get("head_image_616_353") or game.get("image") or game.get("appicon") or ""
    description_lines = [f"发售日期：{game.get('release_date')}"]
    if url:
        description_lines.append(f"Steam：{url}")
    if image:
        description_lines.append(f"图片：{image}")
    description = "\n".join(description_lines)
    html = [f"<h3>{html_escape(name)}</h3>"]
    if image:
        html.append(f'<img src="{html_escape(image)}" width="320" />')
    html.append(f"<p><b>发售日期：</b>{html_escape(game.get('release_date') or '')}</p>")
    if url:
        html.append(f'<p><a href="{html_escape(url)}">Steam 商店页面</a></p>')
    stamp = dtstamp or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VEVENT",
        f"UID:{event_uid(game)}",
        f"DTSTAMP:{stamp}",
        f"DTSTART;VALUE=DATE:{released:%Y%m%d}",
        f"DTEND;VALUE=DATE:{released + timedelta(days=1):%Y%m%d}",
        f"SUMMARY:{escape_ics(name)}",
        f"DESCRIPTION:{escape_ics(description)}",
        f"X-ALT-DESC;FMTTYPE=text/html:{escape_ics(''.join(html))}",
    ]
    if image:
        lines.append(f"IMAGE;VALUE=URI:{image}")
    if url:
        lines.append(f"URL:{url}")
    lines.extend(["TRANSP:TRANSPARENT", "END:VEVENT"])
    return "\n".join(lines)


def render_calendar(blocks):
    header = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//bgzo//heybox-release-ics//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:小黑盒发售排行",
        "X-WR-TIMEZONE:Asia/Shanghai",
        "REFRESH-INTERVAL;VALUE=DURATION:PT24H",
        "X-PUBLISHED-TTL:PT24H",
    ]
    lines = list(header)
    for block in blocks:
        lines.extend(block.split("\n"))
    lines.append("END:VCALENDAR")
    return "".join(fold_line(line) + "\r\n" for line in lines)


def load_existing(path):
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return EVENT_RE.findall(text)


def fold_block(block):
    lines = []
    for line in block.replace("\r\n", "\n").split("\n"):
        lines.append(fold_line(line).replace("\r\n", "\n"))
    return "\n".join(lines)


def extract_dtstamp(block):
    match = re.search(r"^DTSTAMP:(.+)$", block, re.M)
    return match.group(1) if match else None


def update_calendar(path, games):
    entries = []
    uid_index = {}
    for block in load_existing(path):
        uid_match = UID_RE.search(block)
        uid = uid_match.group(1) if uid_match else None
        entries.append([uid, block])
        if uid and uid not in uid_index:
            uid_index[uid] = len(entries) - 1
    added = 0
    updated = 0
    for game in games:
        uid = event_uid(game)
        if uid in uid_index:
            index = uid_index[uid]
            old = entries[index][1]
            old_stamp = extract_dtstamp(old)
            block = build_event(game, old_stamp)
            if block and fold_block(old) != fold_block(block):
                entries[index][1] = fold_block(build_event(game))
                updated += 1
        else:
            block = build_event(game)
            if not block:
                continue
            uid_index[uid] = len(entries)
            entries.append([uid, fold_block(block)])
            added += 1
    blocks = [block for _, block in entries]
    content = render_calendar(blocks)
    if not path.exists() or path.read_text(encoding="utf-8") != content:
        path.write_text(content, encoding="utf-8", newline="")
    return added, updated, len(blocks)


def main():
    games = fetch_all_games()
    added, updated, total = update_calendar(ICS_PATH, games)
    print(f"fetched {len(games)} games, added {added}, updated {updated}, total {total} events")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
