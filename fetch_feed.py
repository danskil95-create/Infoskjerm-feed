"""Henter vær fra MET og overskrifter fra RSS, og skriver feed.json til infoskjermen.

Kjøres av GitHub Actions hver time (se .github/workflows/feed.yml).
Bare Python sitt standardbibliotek, ingen pakker å installere.

Vil du legge til et sted eller en nyhetskilde, endrer du listene PLACES og FEEDS under.
"""
import datetime as dt
import email.utils
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

OSLO = ZoneInfo("Europe/Oslo")
UA = "FjordaneEngineering-infoskjerm/1.0 github.com/danskil95-create/infoskjerm-feed"

# De to første vises som store kort på skjermen, resten i en stripe under.
PLACES = [
    {"name": "Førde", "role": "Verkstedet", "lat": 61.452, "lon": 5.857},
    {"name": "Skei", "role": "Prosjektavdelingen", "lat": 61.573, "lon": 6.480},
    {"name": "Majorstuen", "role": "Hytta", "lat": 59.9295, "lon": 10.7143},
    {"name": "Øvre Årdal", "role": "", "lat": 61.3108, "lon": 7.8020},
]

# take = hvor mange saker fra hver kilde. optional = prøves, men det er greit om den feiler.
FEEDS = [
    {"cat": "Nyheter", "src": "NRK", "url": "https://www.nrk.no/toppsaker.rss", "take": 1},
    {"cat": "Nyheter", "src": "VG", "url": "https://www.vg.no/rss/feed/", "take": 2, "optional": True},
    {"cat": "Vestland", "src": "NRK Vestland", "url": "https://www.nrk.no/vestland/toppsaker.rss", "take": 2},
    # Firda: adressen er ikke bekreftet. Gir den ikke RSS, hoppes den over.
    {"cat": "Sunnfjord", "src": "Firda", "url": "https://www.firda.no/rss", "take": 1, "optional": True},
]
MAX_NEWS = 5
MAX_NEWS_AGE_H = 36


def get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def num(v):
    return v if isinstance(v, (int, float)) else None


def parse_met(data, now):
    ts = data["properties"]["timeseries"]
    rows = []
    for e in ts:
        t = dt.datetime.fromisoformat(e["time"].replace("Z", "+00:00"))
        d = e["data"]
        inst = d.get("instant", {}).get("details", {})
        n1 = d.get("next_1_hours", {})
        n6 = d.get("next_6_hours", {})
        rows.append({
            "t": t, "temp": num(inst.get("air_temperature")),
            "wind": num(inst.get("wind_speed")), "dir": num(inst.get("wind_from_direction")),
            "s1": n1.get("summary", {}).get("symbol_code"), "m1": num(n1.get("details", {}).get("precipitation_amount")),
            "s6": n6.get("summary", {}).get("symbol_code"), "m6": num(n6.get("details", {}).get("precipitation_amount")),
        })
    rows = [r for r in rows if r["temp"] is not None]
    # første rad som ikke er passert med mer enn en halvtime
    future = [r for r in rows if r["t"] >= now - dt.timedelta(minutes=30)]
    if len(future) < 8:
        raise ValueError("for få fremtidige tidspunkt i værvarselet")
    n = future[0]
    hours = [
        {"t": r["t"].strftime("%Y-%m-%dT%H:%M:%SZ"), "temp": r["temp"], "sym": r["s1"], "mm": r["m1"] or 0}
        for r in future[1:8] if r["s1"]
    ]
    today = now.astimezone(OSLO).date()
    by_day = {}
    for r in rows:
        by_day.setdefault(r["t"].astimezone(OSLO).date(), []).append(r)
    days = []
    for day in sorted(by_day):
        if day <= today:
            continue
        D = by_day[day]
        if len(D) < 3:
            continue
        noon = min(D, key=lambda r: abs(r["t"].astimezone(OSLO).hour - 13))
        six = [r for r in D if r["t"].hour in (0, 6, 12, 18) and r["m6"] is not None]
        mm = round(sum(r["m6"] for r in six), 1) if six else (noon["m6"] or noon["m1"] or 0)
        days.append({
            "date": day.isoformat(),
            "sym": noon["s6"] or noon["s1"] or "cloudy",
            "max": max(r["temp"] for r in D), "min": min(r["temp"] for r in D), "mm": mm,
        })
    return {
        "now": {"temp": n["temp"], "sym": n["s1"] or n["s6"] or "cloudy",
                "wind": n["wind"] or 0, "dir": n["dir"] or 0, "mm": n["m1"] or 0},
        "hours": hours, "days": days[:5],
    }


def parse_rss(raw):
    root = ET.fromstring(raw)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate")
        when = None
        if pub:
            try:
                when = email.utils.parsedate_to_datetime(pub)
                if when.tzinfo is None:
                    when = when.replace(tzinfo=dt.timezone.utc)
            except (TypeError, ValueError):
                when = None
        if title:
            items.append({"title": " ".join(title.split()), "link": link, "when": when})
    return items


def main():
    now = dt.datetime.now(dt.timezone.utc)
    problems = []

    places = []
    for p in PLACES:
        try:
            data = json.loads(get(f"https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={p['lat']}&lon={p['lon']}"))
            places.append({"name": p["name"], "role": p["role"], **parse_met(data, now)})
            print(f"vær ok: {p['name']}")
        except Exception as e:  # ett sted som feiler skal ikke stoppe resten
            problems.append(f"vær {p['name']}: {e}")
            print(f"vær FEIL: {p['name']}: {e}", file=sys.stderr)

    news, seen = [], set()
    for f in FEEDS:
        try:
            items = parse_rss(get(f["url"]))
        except Exception as e:
            msg = f"nyheter {f['src']}: {e}"
            if f.get("optional"):
                print(f"hoppet over (valgfri kilde): {msg}")
            else:
                problems.append(msg)
                print(f"nyheter FEIL: {msg}", file=sys.stderr)
            continue
        fresh = [i for i in items if i["when"] is None or now - i["when"] < dt.timedelta(hours=MAX_NEWS_AGE_H)]
        taken = 0
        for i in fresh:
            key = i["link"] or i["title"].lower()
            if key in seen or i["title"].lower() in seen:
                continue
            seen.update({key, i["title"].lower()})
            news.append({"cat": f["cat"], "src": f["src"], "text": i["title"]})
            taken += 1
            if taken >= f["take"]:
                break
        print(f"nyheter ok: {f['src']} ({taken} av {len(items)})")

    # Skjermen trenger minst de to hovedstedene og noen nyheter. Ellers lar vi forrige fil stå.
    main_ok = sum(1 for p in places if p["name"] in ("Førde", "Skei")) == 2
    if not main_ok or len(news) < 2:
        print("Stopper uten å skrive feed.json:", "; ".join(problems) or "for lite data", file=sys.stderr)
        sys.exit(1)

    feed = {
        "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "places": places,
        "news": news[:MAX_NEWS],
    }
    with open("feed.json", "w", encoding="utf-8") as fh:
        json.dump(feed, fh, ensure_ascii=False, indent=1)
    print("feed.json skrevet", feed["updated"], "| problemer:", "; ".join(problems) or "ingen")


if __name__ == "__main__":
    main()
