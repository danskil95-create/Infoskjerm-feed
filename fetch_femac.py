"""Henter vær, havvær og overskrifter til FEMAC-skjermen og skriver femac.json.

Kjøres av GitHub Actions hver time (se .github/workflows/femac.yml).
Bruker hjelpefunksjonene i fetch_feed.py, og bare Python sitt standardbibliotek.

Vil du endre steder, havområder eller nyhetskilder, endrer du listene PLACES, SEA og FEEDS under.
"""
import datetime as dt
import json
import sys

from fetch_feed import get, parse_met, parse_rss

# Vises som tre værkort på skjermen, i denne rekkefølgen.
PLACES = [
    {"name": "Førde", "role": "", "lat": 61.452, "lon": 5.857},
    {"name": "Skei", "role": "Jølster", "lat": 61.573, "lon": 6.480},
    {"name": "Bergen", "role": "", "lat": 60.391, "lon": 5.322},
]

# Punkter til havs. Skjermen viser de fire som ligger nærmest der FEMAC har folk (innen 130 km).
SEA = [
    {"name": "Tampen", "lat": 61.25, "lon": 2.10},
    {"name": "Troll og Oseberg", "lat": 60.70, "lon": 3.30},
    {"name": "Balder og Grane", "lat": 59.25, "lon": 2.40},
    {"name": "Utsirahøgda", "lat": 58.85, "lon": 2.40},
    {"name": "Sleipner", "lat": 58.40, "lon": 1.90},
    {"name": "Ekofisk", "lat": 56.50, "lon": 3.20},
    {"name": "Yme", "lat": 57.80, "lon": 4.50},
    {"name": "Haltenbanken", "lat": 65.10, "lon": 7.00},
    {"name": "Norne og Skarv", "lat": 65.90, "lon": 7.90},
    {"name": "Aasta Hansteen", "lat": 67.07, "lon": 7.00},
    {"name": "Barentshavet", "lat": 71.80, "lon": 21.00},
    {"name": "Vest av Shetland", "lat": 60.90, "lon": -3.90},
]

# urls prøves i rekkefølge til én svarer med saker. match = bare saker der lenka inneholder en av tekstene.
# take = hvor mange saker kilden får i første runde. Alle kilder er valgfrie: feiler én, fylles det på fra de andre.
# Adressene til Offshore.no og E24 er ikke bekreftet. Se i loggen etter første kjøring hvilke som svarer.
FEEDS = [
    {"cat": "Offshore", "src": "Offshore.no", "take": 2,
     "urls": ["https://offshore.no/rss", "https://offshore.no/feed", "https://www.offshore.no/rss.xml"]},
    {"cat": "Energi", "src": "E24", "take": 2,
     "urls": ["https://e24.no/rss2/?seksjon=olje-og-energi", "https://e24.no/rss2/?seksjon=energi-og-klima", "https://e24.no/rss2/"],
     "match": ["/olje-og-energi/", "/energi-og-klima/", "/energi/"]},
    {"cat": "Nyheter", "src": "VG", "take": 2, "urls": ["https://www.vg.no/rss/feed/"]},
]
MAX_NEWS = 6
MAX_NEWS_AGE_H = 48
MET = "https://api.met.no/weatherapi"


def num(v):
    return v if isinstance(v, (int, float)) else None


def rows_from(data, now):
    """Tidsrader fra MET fra nå og fremover: (tidspunkt, instant-verdier)."""
    out = []
    for e in data["properties"]["timeseries"]:
        t = dt.datetime.fromisoformat(e["time"].replace("Z", "+00:00"))
        if t >= now - dt.timedelta(minutes=30):
            out.append((t, e.get("data", {}).get("instant", {}).get("details", {})))
    return out


def parse_sea(wind_data, ocean_data, now):
    """Vind nå fra locationforecast, bølgehøyde nå og høyeste neste døgn fra oceanforecast."""
    out = {}
    if wind_data:
        rows = rows_from(wind_data, now)
        if rows:
            d = rows[0][1]
            out["wind"] = num(d.get("wind_speed"))
            out["dir"] = num(d.get("wind_from_direction"))
            out["gust"] = num(d.get("wind_speed_of_gust"))
    if ocean_data:
        rows = [(t, num(d.get("sea_surface_wave_height"))) for t, d in rows_from(ocean_data, now)]
        rows = [(t, w) for t, w in rows if w is not None]
        if rows:
            out["wave"] = rows[0][1]
            day = [w for t, w in rows if t <= now + dt.timedelta(hours=24)]
            out["wmax"] = max(day) if day else rows[0][1]
    return {k: round(v, 1) for k, v in out.items() if v is not None}


def pick_news(sources, limit):
    """Første runde gir hver kilde sin kvote, så fylles det på etter tur til lista er full."""
    news, used = [], [0] * len(sources)
    for i, (f, items) in enumerate(sources):
        for it in items[: f["take"]]:
            news.append({"cat": f["cat"], "src": f["src"], "text": it["title"]})
            used[i] += 1
    more = True
    while len(news) < limit and more:
        more = False
        for i, (f, items) in enumerate(sources):
            if len(news) < limit and used[i] < len(items):
                # nye saker fra en kilde legges rett etter kildens forrige sak, så kildene står samlet
                at = max(j for j, n in enumerate(news) if n["src"] == f["src"]) + 1 if used[i] else len(news)
                news.insert(at, {"cat": f["cat"], "src": f["src"], "text": items[used[i]]["title"]})
                used[i] += 1
                more = True
    return news[:limit]


def fetch_source(f, now, seen):
    """Prøver adressene etter tur og gir ferske, unike saker fra den første som har noe."""
    last = None
    for url in f["urls"]:
        try:
            items = parse_rss(get(url))
        except Exception as e:
            last = f"{url}: {e}"
            continue
        if f.get("match"):
            items = [i for i in items if any(m in i["link"] for m in f["match"])]
        fresh = [i for i in items if i["when"] is None or now - i["when"] < dt.timedelta(hours=MAX_NEWS_AGE_H)]
        out = []
        for i in fresh:
            key = i["link"] or i["title"].lower()
            if key in seen or i["title"].lower() in seen:
                continue
            seen.update({key, i["title"].lower()})
            out.append(i)
        if out:
            print(f"nyheter ok: {f['src']} ({len(out)} saker fra {url})")
            return out
        last = f"{url}: ingen saker som passer"
    print(f"hoppet over {f['src']}: {last}")
    return []


def main():
    now = dt.datetime.now(dt.timezone.utc)
    problems = []

    places = []
    for p in PLACES:
        try:
            data = json.loads(get(f"{MET}/locationforecast/2.0/compact?lat={p['lat']}&lon={p['lon']}"))
            places.append({"name": p["name"], "role": p["role"], **parse_met(data, now)})
            print(f"vær ok: {p['name']}")
        except Exception as e:
            problems.append(f"vær {p['name']}: {e}")
            print(f"vær FEIL: {p['name']}: {e}", file=sys.stderr)

    sea = []
    for p in SEA:
        q = f"lat={p['lat']}&lon={p['lon']}"
        wind = ocean = None
        try:
            wind = json.loads(get(f"{MET}/locationforecast/2.0/complete?{q}"))
        except Exception as e:
            print(f"havvær: ingen vind for {p['name']}: {e}")
        try:
            ocean = json.loads(get(f"{MET}/oceanforecast/2.0/complete?{q}"))
        except Exception as e:  # utenfor dekningsområdet eller midlertidig feil: da vises bare vinden
            print(f"havvær: ingen bølger for {p['name']}: {e}")
        try:
            vals = parse_sea(wind, ocean, now)
        except Exception as e:
            vals = {}
            print(f"havvær FEIL: {p['name']}: {e}", file=sys.stderr)
        if "wave" in vals or "wind" in vals:
            sea.append({"name": p["name"], "lat": p["lat"], "lon": p["lon"], **vals})
            print(f"havvær ok: {p['name']} {vals}")

    seen = set()
    news = pick_news([(f, fetch_source(f, now, seen)) for f in FEEDS], MAX_NEWS)

    # Skjermen trenger alle tre stedene. Ellers lar vi forrige fil stå.
    if len(places) < len(PLACES):
        print("Stopper uten å skrive femac.json:", "; ".join(problems) or "for lite data", file=sys.stderr)
        sys.exit(1)

    feed = {"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "places": places, "sea": sea, "news": news}
    with open("femac.json", "w", encoding="utf-8") as fh:
        json.dump(feed, fh, ensure_ascii=False, indent=1)
    print("femac.json skrevet", feed["updated"], "| steder:", len(places), "| havpunkter:", len(sea), "| nyheter:", len(news))


if __name__ == "__main__":
    main()
