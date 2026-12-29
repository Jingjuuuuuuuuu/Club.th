#!/usr/bin/env python3
"""Build the events board.

Reads the public event listings of iwelty.com and eventpass.co, the hand-kept
lists in this repo (extra-events.txt, going.txt, clubs.txt) and the archive
from earlier runs (data/events.json), then writes the site into _site/.

Only the Python standard library is used.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = os.path.join(ROOT, "data", "events.json")
GOING_FILE = os.path.join(ROOT, "going.txt")
EXTRA_FILE = os.path.join(ROOT, "extra-events.txt")
CLUBS_FILE = os.path.join(ROOT, "clubs.txt")
SITE_SRC = os.path.join(ROOT, "site")
OUT = os.path.join(ROOT, "_site")

BKK = datetime.timezone(datetime.timedelta(hours=7))  # Thailand has no daylight saving
REPO = os.environ.get("GITHUB_REPOSITORY", "")
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
USER_AGENT = "events-board/1.0 (+https://github.com/%s; friends' events calendar, 2 runs a day)" % (
    REPO or "events-board"
)

IWELTY_FEED = "https://iwelty.com/api/events"   # robots.txt of iwelty.com allows /api/events
IWELTY_LIST = "https://iwelty.com/events"       # public listing page, read only for the price labels
# robots.txt of eventpass.co allows its pages and disallows /api/, so only the two public pages are read.
EVENTPASS_TICKETS = "https://www.eventpass.co/ticket"
EVENTPASS_POSTS = "https://www.eventpass.co/event"
KEEP_PAST_DAYS = 45                             # past events nobody joined are dropped after this
KEEP_POST_DAYS = 60
MAX_POSTS = 120
MAX_BYTES = 5_000_000

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STAMP = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})")
SAFE_ID = re.compile(r"^[A-Za-z0-9._~-]{1,120}$")
RUN_WORDS = re.compile(r"\b(run|runs|running|runner|marathon|jog|jogging)\b", re.I)
RUN_THAI = ("วิ่ง", "มาราธอน")


def now():
    return datetime.datetime.now(BKK)


def log(msg):
    print(msg, flush=True)


# ---------------------------------------------------------------- fetching

def http_get(url, accept):
    """GET a public URL, two retries, as an honestly named client."""
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
            with urllib.request.urlopen(req, timeout=30) as res:
                body = res.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise ValueError("response is larger than expected")
            return body.decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as err:
            last = err
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("could not read %s: %s" % (url, last))


def clean(value, limit):
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()[:limit]


def https_only(value):
    value = clean(value, 600)
    return value if value.startswith("https://") else ""


def hhmm(value):
    m = re.match(r"^(\d{1,2}):(\d{2})", value or "")
    return "%02d:%s" % (int(m.group(1)), m.group(2)) if m else ""


def kind_of(title, category, link="", default="wellness"):
    text = "%s %s" % (title, category)
    if category.strip().lower().startswith("class") or "คลาส" in text:
        return "class"
    if RUN_WORDS.search(text) or any(w in text for w in RUN_THAI) or "thai.run" in link:
        return "run"
    return default


def blank_event():
    return {
        "id": "", "source": "", "title": "", "url": "", "date": "", "end_date": "",
        "start_time": "", "end_time": "", "location": "", "category": "", "kind": "wellness",
        "description": "", "price": "", "price_from": False, "sale": "",
        "capacity": None, "spots_left": None, "reg_start": "", "reg_end": "", "image": "",
    }


# ------------------------------------------------------------------ iwelty

def iwelty_prices():
    """Price labels as shown on the public listing page, keyed by event id."""
    page = http_get(IWELTY_LIST, "text/html")
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    cards = [(m.group(1), m.end()) for m in re.finditer(r'href="/events/([0-9a-f-]{36})"', page)]
    label = re.compile(r">\s*(฿\s*[\d,]+(?:\s*[-–]\s*฿?\s*[\d,]+)?|ฟรี|Free)\s*<")
    prices = {}
    for i, (event_id, pos) in enumerate(cards):
        end = cards[i + 1][1] if i + 1 < len(cards) else pos + 8000
        found = label.search(page[pos:min(end, pos + 8000)])
        if found and event_id not in prices:
            text = re.sub(r"\s+", "", found.group(1))
            prices[event_id] = "ฟรี" if text.lower() in ("ฟรี", "free") else text
    return prices


def fetch_iwelty():
    rows, offset, limit = [], 0, 50
    while True:
        page = json.loads(http_get("%s?limit=%d&offset=%d" % (IWELTY_FEED, limit, offset), "application/json"))
        batch = page.get("data") if isinstance(page, dict) else None
        if not isinstance(batch, list):
            raise RuntimeError("iwelty feed has an unexpected shape")
        rows += batch
        offset += len(batch)
        total = page.get("count")
        if len(batch) < limit or (isinstance(total, int) and offset >= total) or offset >= 1000:
            break
        time.sleep(1)
    if not rows:
        raise RuntimeError("iwelty feed came back empty")

    notes = []
    try:
        time.sleep(1)
        prices = iwelty_prices()
    except Exception as err:  # prices are a nice-to-have; the feed is what matters
        prices = {}
        notes.append("prices could not be read this run")
        log("WARN iwelty prices: %s" % err)

    events = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        event_id = clean(row.get("id"), 40).lower()
        date = clean(row.get("date"), 10)
        title = clean(row.get("title"), 200)
        if not (UUID.match(event_id) and DATE.match(date) and title):
            continue
        end_date = clean(row.get("end_date"), 10)
        category = clean(row.get("category"), 60)
        reg_start = clean(row.get("registration_start_date"), 10)
        reg_end = clean(row.get("registration_end_date"), 10)
        event = blank_event()
        event.update({
            "id": "iwelty:" + event_id,
            "source": "iwelty",
            "title": title,
            "url": "https://iwelty.com/events/" + event_id,
            "date": date,
            "end_date": end_date if DATE.match(end_date) else "",
            "start_time": hhmm(clean(row.get("start_time"), 8)),
            "end_time": hhmm(clean(row.get("end_time"), 8)),
            "location": clean(row.get("location"), 200),
            "category": category,
            "kind": kind_of(title, category),
            "description": clean(row.get("description"), 400),
            "price": prices.get(event_id, ""),
            "capacity": row.get("capacity") if isinstance(row.get("capacity"), int) else None,
            "spots_left": row.get("spots_left") if isinstance(row.get("spots_left"), int) else None,
            "reg_start": reg_start if DATE.match(reg_start) else "",
            "reg_end": reg_end if DATE.match(reg_end) else "",
            "image": https_only(row.get("image_url")),
        })
        events.append(event)
    if not events:
        raise RuntimeError("iwelty feed had no usable events")
    return {"events": events, "posts": [], "notes": notes}


# --------------------------------------------------------------- eventpass

def page_props(url):
    """The data a Next.js page carries inside its own HTML."""
    page = http_get(url, "text/html")
    found = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if not found:
        raise RuntimeError("no page data found in %s" % url)
    props = json.loads(found.group(1)).get("props", {}).get("pageProps")
    if not isinstance(props, dict):
        raise RuntimeError("unexpected page data in %s" % url)
    return props


def local_stamp(value):
    """Eventpass writes local Bangkok time with a Z suffix: 2026-12-19T19:00:00.000Z is 19:00."""
    m = STAMP.match(value if isinstance(value, str) else "")
    return (m.group(1), m.group(2)) if m else ("", "")


def eventpass_tickets():
    rows = page_props(EVENTPASS_TICKETS).get("ticketList")
    if not isinstance(rows, list) or not rows:
        raise RuntimeError("eventpass ticket list is missing or empty")
    events = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        ticket_id = clean(row.get("ticketID"), 40)
        tag = clean(row.get("ticketTag"), 120)
        title = clean(row.get("ticketName"), 200) or clean(row.get("eventName"), 200)
        date, start_time = local_stamp(row.get("eventStartDate"))
        end_date, end_time = local_stamp(row.get("eventEndDate"))
        if not (SAFE_ID.match(ticket_id) and SAFE_ID.match(tag) and title and date):
            continue
        if end_date and end_time < "06:00":
            # a night that runs past midnight still belongs to the day before
            end_date = (datetime.date.fromisoformat(end_date) - datetime.timedelta(days=1)).isoformat()
        if not end_date or end_date <= date:
            end_date = ""
        venue = clean(row.get("venueName"), 160)
        province = clean(row.get("provinceName"), 60)
        if province and province not in venue:
            venue = (venue + " " + province).strip()
        price = row.get("ticketStartPrice")
        if row.get("isFreeTicket") is True or price == 0:
            label, price_from = "ฟรี", False
        elif isinstance(price, (int, float)) and price > 0:
            label, price_from = "฿{:,.0f}".format(price), True
        else:
            label, price_from = "", False
        status = clean(row.get("ticketStatus"), 20).lower()
        event = blank_event()
        event.update({
            "id": "eventpass:" + ticket_id,
            "source": "eventpass",
            "title": title,
            "url": "https://ticket.eventpass.co/event-detail/" + tag,
            "date": date,
            "end_date": end_date,
            "start_time": start_time,
            "end_time": "" if end_time >= "23:59" else end_time,
            "location": venue,
            "kind": kind_of(title, "", default="other"),
            "price": label,
            "price_from": price_from,
            "sale": "open" if status == "now" else "full" if status == "soldout" else "",
            "image": https_only(row.get("ticketImage")),
        })
        events.append(event)
    if not events:
        raise RuntimeError("eventpass ticket list had no usable events")
    return events


def eventpass_posts():
    props = page_props(EVENTPASS_POSTS)
    rows = []
    for key in ("resAllList", "resThisWeek", "resComingUpList"):
        part = props.get(key)
        rows += part.get("eventList") or [] if isinstance(part, dict) else []
    posts, seen = [], set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = clean(row.get("uniqueKey"), 40)
        title = clean(row.get("eventName"), 240)
        if not (SAFE_ID.match(key) and title) or key in seen:
            continue
        seen.add(key)
        m = re.match(r"^(\d{2})-(\d{2})-(\d{4}) (\d{2}:\d{2})", clean(row.get("publishDate"), 20))
        published = "%s-%s-%s %s" % (m.group(3), m.group(2), m.group(1), m.group(4)) if m else ""
        if not published:
            day, clock = local_stamp(row.get("creatorDate"))
            published = ("%s %s" % (day, clock)).strip()
        sub = row.get("subEventType")
        # The page address is /event/<any words>/<key>; the words are only there to be readable.
        words = re.sub(r"[\s/\\?#%\"'<>|]+", "-", title.lower()).strip("-")[:80] or "event"
        posts.append({
            "id": "eventpass:" + key,
            "source": "eventpass",
            "title": title,
            "url": "https://www.eventpass.co/th/event/%s/%s" % (urllib.parse.quote(words, safe="-"), key),
            "category": clean(sub.get("name"), 60) if isinstance(sub, dict) else "",
            "published": published,
        })
    if not posts:
        raise RuntimeError("eventpass post list had no usable posts")
    return posts


def fetch_eventpass():
    events = eventpass_tickets()
    time.sleep(1)
    return {"events": events, "posts": eventpass_posts(), "notes": []}


SOURCES = [
    {"key": "iwelty", "name": "iwelty", "url": "https://iwelty.com", "fetch": fetch_iwelty},
    {"key": "eventpass", "name": "Eventpass", "url": "https://www.eventpass.co", "fetch": fetch_eventpass},
]


# ------------------------------------------------------- hand-kept lists

def parse_date(text):
    """2027-01-18, 18/1/2027 or 18/1/2570 (Buddhist year) -> 2027-01-18."""
    text = text.strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", text)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.match(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})$", text)
        if not m:
            return ""
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2500 if y >= 43 else 2000
    if y > 2400:
        y -= 543
    try:
        return datetime.date(y, mo, d).isoformat()
    except ValueError:
        return ""


def read_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as fh:
        return [(n, line.strip()) for n, line in enumerate(fh, 1)]


def read_extra_events(warnings):
    """Lines of: date | title | place | link   (place and link may be left out)."""
    events = []
    for n, line in read_lines(EXTRA_FILE):
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        date = parse_date(parts[0]) if parts else ""
        title = clean(parts[1], 200) if len(parts) > 1 else ""
        if not date or not title:
            warnings.append({
                "th": "extra-events.txt บรรทัด %d อ่านไม่ออก (ต้องเป็น วันที่ | ชื่องาน | สถานที่ | ลิงก์)" % n,
                "en": "extra-events.txt line %d could not be read (it should be: date | event name | place | link)" % n,
            })
            continue
        link = https_only(parts[3]) if len(parts) > 3 else ""
        key = hashlib.sha1((link or "%s|%s" % (date, title)).encode("utf-8")).hexdigest()[:12]
        event = blank_event()
        event.update({
            "id": "extra:" + key,
            "source": "thairun" if "thai.run" in link else "extra",
            "title": title, "url": link, "date": date,
            "location": clean(parts[2], 200) if len(parts) > 2 else "",
            "kind": kind_of(title, "", link),
        })
        events.append(event)
    return events


def read_going(warnings):
    """Lines of: event number: name, name, name"""
    going = {}
    for n, line in read_lines(GOING_FILE):
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(\d{1,5})\s*[:：=\-]?\s*(.*)$", line)
        if not m:
            warnings.append({
                "th": "going.txt บรรทัด %d อ่านไม่ออก (ต้องเป็น เลขงาน: ชื่อ, ชื่อ)" % n,
                "en": "going.txt line %d could not be read (it should be: event number: name, name)" % n,
            })
            continue
        names = re.split(r"[,，、/]", m.group(2))  # commas only, so a name may contain a space
        bucket = going.setdefault(int(m.group(1)), [])
        for name in names:
            name = clean(name, 30)
            if name and name.lower() not in [b.lower() for b in bucket] and len(bucket) < 80:
                bucket.append(name)
    return going


def read_clubs(warnings):
    """Lines of: name | category | activities | website | instagram | facebook | reference link"""
    clubs = []
    for n, line in read_lines(CLUBS_FILE):
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")] + [""] * 7
        name = clean(parts[0], 120)
        if not name:
            warnings.append({
                "th": "clubs.txt บรรทัด %d ไม่มีชื่อคลับ" % n,
                "en": "clubs.txt line %d has no club name" % n,
            })
            continue
        clubs.append({
            "name": name,
            "category": clean(parts[1], 60),
            "activities": clean(parts[2], 200),
            "website": https_only(parts[3]),
            "instagram": https_only(parts[4]),
            "facebook": https_only(parts[5]),
            "link": https_only(parts[6]),
        })
    return clubs


# ------------------------------------------------------------- building

def load_archive():
    try:
        with open(ARCHIVE, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("events"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"events": [], "posts": [], "codes": {}, "next_code": 1, "sources": {}}


def main():
    stamp = now()
    today = stamp.date().isoformat()
    archive = load_archive()
    codes = {k: v for k, v in (archive.get("codes") or {}).items() if isinstance(v, int)}
    next_code = max([archive.get("next_code") or 1] + [v + 1 for v in codes.values()])
    known = {}
    for old in archive["events"]:
        if isinstance(old, dict) and "id" in old:
            event = blank_event()
            event.update(old)
            known[event["id"]] = event
    posts = {p["id"]: p for p in archive.get("posts") or [] if isinstance(p, dict) and "id" in p}
    sources = archive.get("sources") or {}
    warnings = []
    failed = []

    for src in SOURCES:
        key = src["key"]
        state = dict(sources.get(key) or {})
        state.update({"key": key, "name": src["name"], "url": src["url"], "checked_at": stamp.isoformat()})
        try:
            got = src["fetch"]()
            seen = set()
            for event in got["events"]:
                old = known.get(event["id"], {})
                if not event["price"] and old.get("price"):
                    event["price"] = old["price"]  # keep the last price we saw if it could not be read
                    event["price_from"] = bool(old.get("price_from"))
                event["first_seen"] = old.get("first_seen") or stamp.isoformat()
                event["gone"] = False
                known[event["id"]] = event
                seen.add(event["id"])
            for event in known.values():
                if event.get("source") == key and event["id"] not in seen:
                    event["gone"] = True
            for post in got["posts"]:
                posts[post["id"]] = post
            state.update({"ok": True, "error": "", "count": len(got["events"]), "posts": len(got["posts"]),
                          "ok_at": stamp.isoformat(), "notes": got["notes"]})
            log("%s: %d events, %d posts" % (key, len(got["events"]), len(got["posts"])))
        except Exception as err:
            state.update({"ok": False, "error": str(err)[:300]})
            failed.append(key)
            log("ERROR %s: %s" % (key, err))
        sources[key] = state

    # --- events typed in by hand (this file is the whole truth for them)
    for event_id in [i for i, e in known.items() if e.get("source") in ("extra", "thairun")]:
        del known[event_id]
    for event in read_extra_events(warnings):
        event["first_seen"] = stamp.isoformat()
        event["gone"] = False
        known[event["id"]] = event

    # --- event numbers: given once, never reused
    for event in sorted(known.values(), key=lambda e: (e["date"], e["title"])):
        if event["id"] not in codes:
            codes[event["id"]] = next_code
            next_code += 1
        event["code"] = codes[event["id"]]

    # --- who is going
    going = read_going(warnings)
    by_code = {e["code"]: e for e in known.values()}
    for code in sorted(going):
        if code not in by_code:
            warnings.append({
                "th": "going.txt: ไม่มีงานเลข %d" % code,
                "en": "going.txt: there is no event number %d" % code,
            })
    for event in known.values():
        event["going"] = going.get(event["code"], [])

    clubs = read_clubs(warnings)

    # --- drop long-past events nobody joined, and old posts
    cutoff = (stamp.date() - datetime.timedelta(days=KEEP_PAST_DAYS)).isoformat()
    events = [e for e in known.values() if (e.get("end_date") or e["date"]) >= cutoff or e["going"]]
    events.sort(key=lambda e: (e["date"], e.get("start_time") or "99", e["title"]))
    post_cutoff = (stamp.date() - datetime.timedelta(days=KEEP_POST_DAYS)).isoformat()
    post_list = [p for p in posts.values() if not p.get("published") or p["published"][:10] >= post_cutoff]
    post_list.sort(key=lambda p: (p.get("published") or "", p["id"]), reverse=True)
    post_list = post_list[:MAX_POSTS]

    archive_out = {"events": events, "posts": post_list, "codes": codes, "next_code": next_code, "sources": sources}
    os.makedirs(os.path.dirname(ARCHIVE), exist_ok=True)
    with open(ARCHIVE, "w", encoding="utf-8") as fh:
        json.dump(archive_out, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")

    # --- the site
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(SITE_SRC, OUT)
    site_data = {
        "generated_at": stamp.isoformat(),
        "today": today,
        "repo": REPO,
        "branch": BRANCH,
        "sources": [sources[s["key"]] for s in SOURCES if s["key"] in sources],
        "events": events,
        "posts": post_list,
        "clubs": clubs,
        "warnings": warnings,
    }
    with open(os.path.join(OUT, "data.json"), "w", encoding="utf-8") as fh:
        json.dump(site_data, fh, ensure_ascii=False, separators=(",", ":"))
    open(os.path.join(OUT, ".nojekyll"), "w").close()

    upcoming = sum(1 for e in events if (e.get("end_date") or e["date"]) >= today)
    log("site built: %d events (%d upcoming), %d posts, %d clubs, %d warnings"
        % (len(events), upcoming, len(post_list), len(clubs), len(warnings)))
    for w in warnings:
        log("WARN %s" % w["en"])
    if failed:
        # The site is still published with the last good data; the run is marked failed afterwards.
        with open(os.path.join(ROOT, ".source-failed"), "w", encoding="utf-8") as fh:
            fh.write(", ".join(failed))


if __name__ == "__main__":
    sys.exit(main())
