#!/usr/bin/env python3
"""Keep data/geocodes.json up to date for the Schedule page meetings map.

Reads the in-person meeting addresses in data/meetings.json and, for every address that is
not already in the cache data/geocodes.json, looks up map coordinates once with
OpenStreetMap Nominatim (free, no key). Cached addresses are never looked up again, so a
normal weekly run makes no network requests unless the spreadsheet has a new address.

Usage (run after scripts/xlsx_to_json.py regenerates data/meetings.json):
    python3 scripts/geocode_meetings.py            # geocode missing addresses, update cache
    python3 scripts/geocode_meetings.py --check    # no network; exit 1 if any address is missing

Rules
- The cache key is the address exactly as written in the sheet / meetings.json ("location").
  Displayed addresses are never changed.
- For the lookup only, the query is built exactly like the existing Google Maps links:
  append the meeting's city (from the meeting name) if the address has no city, then ", UT".
- A result is accepted only if it lies in Utah County (lat 40.2-40.6, lng -112.0 to -111.6).
  If the first query fails or lands outside, simple variants are tried (punctuation removed,
  street suffix spelled out). If nothing acceptable is found, the address is reported and
  NOT cached, so no wrong pin is placed; the map then lists that address under the map.
- Nominatim usage policy: identifying User-Agent, at most 1 request per second.
- Zoom/phone meetings have no address and are ignored.
"""
import argparse, json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CITIES = ["American Fork", "Pleasant Grove", "Cedar Hills", "Highland", "Lehi", "Alpine", "Saratoga Springs"]
BOUNDS = (40.2, 40.6, -112.0, -111.6)  # lat_min, lat_max, lng_min, lng_max
UA = "healinginaf.com-meetings-map/1.0 (American Fork ARP meeting schedule; https://healinginaf.com)"
SUFFIX = {"st": "Street", "st.": "Street", "dr": "Drive", "dr.": "Drive", "blvd": "Boulevard", "blvd.": "Boulevard",
          "ave": "Avenue", "ave.": "Avenue", "rd": "Road", "rd.": "Road", "ln": "Lane", "ln.": "Lane",
          "ct": "Court", "ct.": "Court", "cir": "Circle", "cir.": "Circle", "pkwy": "Parkway", "pkwy.": "Parkway"}


def map_query(location, city):
    """Same query the Google Maps links use (see scripts/xlsx_to_json.py)."""
    q = location if (any(x.lower() in location.lower() for x in CITIES) or not city) else f"{location}, {city}"
    if "ut" not in q.lower().split(", ")[-1].split():
        q += ", UT"
    return q


def variants(q):
    out = [q]
    nopunct = re.sub(r"\s+", " ", q.replace(".", "").replace(",", ", ")).replace(" ,", ",")
    nopunct = re.sub(r",\s*,", ",", nopunct)
    out.append(nopunct)
    words = nopunct.replace(",", " ,").split()
    spelled = " ".join(SUFFIX.get(w.lower(), w) for w in words).replace(" ,", ",")
    out.append(spelled)
    seen, res = set(), []
    for v in out:
        v = re.sub(r"\s+", " ", v).strip()
        if v not in seen:
            seen.add(v)
            res.append(v)
    return res


def in_bounds(lat, lng):
    return BOUNDS[0] <= lat <= BOUNDS[1] and BOUNDS[2] <= lng <= BOUNDS[3]


_last = [0.0]


def nominatim(q):
    wait = 1.1 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"format": "jsonv2", "limit": 3, "countrycodes": "us", "q": q})
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
    finally:
        _last[0] = time.time()
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--meetings", default=str(ROOT / "data" / "meetings.json"))
    ap.add_argument("--cache", default=str(ROOT / "data" / "geocodes.json"))
    ap.add_argument("--check", action="store_true", help="report missing addresses without contacting Nominatim")
    a = ap.parse_args()

    meetings = json.loads(Path(a.meetings).read_text())["meetings"]
    cache_path = Path(a.cache)
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    entries = cache.setdefault("addresses", {})

    wanted = {}  # exact address -> city
    for m in meetings:
        if m.get("format") == "in-person" and m.get("location"):
            wanted.setdefault(m["location"], m.get("city", ""))

    missing = [loc for loc in wanted if loc not in entries]
    stale = [loc for loc in entries if loc not in wanted]
    problems = []

    if a.check:
        for loc in missing:
            print(f"MISSING from geocode cache: {loc!r}")
        print(f"{len(wanted)} in-person addresses, {len(missing)} missing, {len(stale)} cached addresses no longer used")
        sys.exit(1 if missing else 0)

    changed = False
    for loc in missing:
        found = None
        for q in variants(map_query(loc, wanted[loc])):
            try:
                results = nominatim(q)
            except Exception as e:  # network error: report, do not cache
                problems.append(f"{loc!r}: lookup failed ({e})")
                results = []
                break
            for r in results:
                lat, lng = float(r["lat"]), float(r["lon"])
                if in_bounds(lat, lng):
                    found = {"lat": round(lat, 6), "lng": round(lng, 6), "query": q,
                             "matched": r.get("display_name", ""), "source": "OpenStreetMap Nominatim"}
                    break
                problems.append(f"{loc!r}: result for {q!r} outside Utah County ({lat}, {lng}), ignored")
            if found:
                break
        if found:
            entries[loc] = found
            changed = True
            print(f"Geocoded {loc!r} -> {found['lat']}, {found['lng']} ({found['matched']})")
        else:
            problems.append(f"{loc!r}: NOT GEOCODED - no acceptable result; it will be listed under the map instead of pinned")

    if changed:
        out = {
            "_comment": "Map coordinates for in-person meeting addresses, used by the Schedule page map. "
                        "Keys are addresses exactly as written in the spreadsheet. Maintained by "
                        "scripts/geocode_meetings.py, which looks up only addresses missing here. "
                        "Zoom/phone meetings are never mapped. See CONTENT-EDITING.md.",
            "addresses": dict(sorted(entries.items())),
        }
        cache_path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
        print(f"Updated {cache_path}")
    else:
        print("Geocode cache already has every in-person address; nothing to do." if not missing else "No new coordinates saved.")

    for loc in stale:
        print(f"Note: cached address no longer in the schedule (left in cache): {loc!r}")
    for p in problems:
        print("WARNING: " + p, file=sys.stderr)
    sys.exit(2 if any("NOT GEOCODED" in p or "lookup failed" in p for p in problems) else 0)


if __name__ == "__main__":
    main()
