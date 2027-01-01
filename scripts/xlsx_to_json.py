#!/usr/bin/env python3
"""Convert the AF ARP meeting schedule spreadsheet into data/meetings.json.

Source of truth: Elder Randy Olsen's live Google Sheet
"Meeting Schedule - AF ARP 10-5-26.xlsx" (Drive file id 1Pi_yt9pXG-EfyyaJhMvBVvvCg03-QfiO,
owner randyolsen777@gmail.com). The earlier temporary copy shared by jwarner7 is retired.
Never use the old "American Fork ARP Meeting Schedule" PDF.

Usage:
    pip install openpyxl
    python3 scripts/xlsx_to_json.py "Meeting Schedule - AF ARP 10-5-26.xlsx" \
        --updated 2026-10-30T16:50:55Z [--sheet Regular] [--out data/meetings.json]

    --updated is the Drive file's modifiedTime (RFC 3339, e.g. 2026-10-30T16:50:55Z), which
    is converted to America/Denver; a plain YYYY-MM-DD (already a Denver date) also works.
    Always pass it: the site's "Schedule last updated" date must be the Drive modified date,
    not the date typed inside the sheet.

What it does
- Reads ONE sheet (default "Regular", else the first sheet). It never reads the
  "With Facilitators" sheet: that sheet contains participant first names that
  must NOT be published.
- Finds each section by its header row (column B == "Audience"), e.g.
  "General Addiction - In-person Meetings" or "General Addiction - ZOOM Meetings".
- Every row under a section whose Day column is a weekday becomes a meeting.
- Values are copied as written (whitespace tidied only). Times are kept as
  written in "time"; a parsed 24h "time_sort" is added only for sorting.
- The schedule date ("Schedule last updated") comes from --updated, i.e. the Drive
  file's modifiedTime converted to America/Denver. Only if --updated is missing does it
  fall back to the first date cell inside the sheet, with a warning.
- Addresses are copied from the sheet exactly as written (whitespace tidied only).
  Do not add cities, states, or other corrections in the script; any change must be
  made in the spreadsheet itself.
- Zoom meetings keep join link (column E), meeting ID (column G), and passcode
  (column H) exactly as written. The call-in number is taken from the sheet text
  (for example "call 253-..."). Blank cells stay blank; nothing is invented.
- "Kallas" is dropped from group_leaders (that name is no longer published).
  Other leader names on the same row are kept.
- After writing meetings.json it runs scripts/geocode_meetings.py, which adds map
  coordinates to data/geocodes.json for any in-person address not already cached
  (used by the Schedule page meetings map). Use --skip-geocode to skip that step.

Review the diff of data/meetings.json before committing.
"""
import argparse, datetime as dt, json, re, sys, urllib.parse
from zoneinfo import ZoneInfo
from pathlib import Path

try:
    import openpyxl
except ImportError:
    sys.exit("Please install openpyxl: pip install openpyxl")

DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
CITIES = ["American Fork", "Pleasant Grove", "Cedar Hills", "Highland", "Lehi", "Alpine", "Saratoga Springs"]


def clean(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, dt.time):
        return v.strftime("%-I:%M")
    return re.sub(r"\s+", " ", str(v)).strip()


def time_sort(raw):
    """Return 'HH:MM' (24h) for sorting, or '' if it can't be parsed. Display uses the raw value."""
    t = raw.lower().replace(".", "").strip()
    if t == "noon":
        return "12:00"
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$", t)
    if not m:
        return ""
    h, mnt, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap == "pm" and h != 12:
        h += 12
    elif ap == "am" and h == 12:
        h = 0
    elif ap is None and 1 <= h <= 11:
        h += 12  # ARP evening meetings written without am/pm (e.g. "7:30") are assumed PM for sorting only
    return f"{h:02d}:{mnt:02d}"


def parse_updated(s):
    """Drive modifiedTime (RFC 3339) -> America/Denver date (YYYY-MM-DD). Plain dates pass through."""
    s = s.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return dt.date.fromisoformat(s).isoformat()
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        sys.exit("--updated timestamp needs a zone (e.g. ...Z). Use the Drive modifiedTime as given.")
    return t.astimezone(ZoneInfo("America/Denver")).date().isoformat()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def drop_kallas(leaders):
    """Remove the unpublished 'Kallas' name from a slash-separated leader list."""
    if not leaders or "kallas" not in leaders.lower():
        return leaders
    kept = [part for part in leaders.split("/") if part.strip().lower() != "kallas"]
    return "/".join(kept)


def zoom_call_in(rows):
    """Call-in number written in the sheet (e.g. 'call 253-215-8782'), or ''."""
    for r in rows:
        for v in r:
            if isinstance(v, str):
                m = re.search(r"call\s+([\d\-\(\) ]{10,})", v, re.I)
                if m:
                    return m.group(1).strip()
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("--updated", help="Drive modifiedTime of the spreadsheet (e.g. 2026-10-30T16:50:55Z) or YYYY-MM-DD in America/Denver")
    ap.add_argument("--sheet", default="Regular")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data" / "meetings.json"))
    ap.add_argument("--skip-geocode", action="store_true", help="do not update data/geocodes.json (meetings map coordinates)")
    ap.add_argument("--geocodes", help="geocode cache path (default data/geocodes.json)")
    a = ap.parse_args()

    wb = openpyxl.load_workbook(a.xlsx, data_only=True)
    ws = wb[a.sheet] if a.sheet in wb.sheetnames else wb.worksheets[0]
    if "facilitator" in ws.title.lower():
        sys.exit("Refusing to read a 'With Facilitators' sheet (contains participant names).")

    rows = [[c.value for c in r] for r in ws.iter_rows(max_col=10)]
    updated = None
    for r in rows:
        for v in r:
            if updated is None and isinstance(v, dt.datetime):
                updated = v.date().isoformat()

    if a.updated:
        updated = parse_updated(a.updated)
    else:
        print("WARNING: --updated not given; using the date typed inside the sheet. "
              "Pass the Drive modifiedTime instead.", file=sys.stderr)

    phone = zoom_call_in(rows)
    meetings, section, is_zoom, seen = [], "", False, {}
    for r in rows:
        r = (r + [None] * 10)[:10]
        a_, b, c, d, e, f, g, h = (clean(x) for x in r[:8])
        if b == "Audience":
            section = a_
            is_zoom = "zoom" in a_.lower() or e.lower().startswith("zoom")
            continue
        if not a_ or c not in DAYS:
            continue
        type_ = section.split(" - ")[0].strip() if section else ""
        city = next((x for x in CITIES if a_.lower().startswith(x.lower())), "")
        focus = a_.split(" - ", 1)[1] if " - " in a_ else a_
        if is_zoom:
            focus = re.sub(r"^ZOOM/Phone-In\s*", "", focus, flags=re.I)
        m = {
            "name": a_,
            "focus": focus.strip(),
            "type": type_,
            "section": section,
            "format": "zoom" if is_zoom else "in-person",
            "audience": b,
            "day": c,
            "time": d,
            "time_sort": time_sort(d),
            "city": city,
        }
        if is_zoom:
            # Columns E/G/H: join link, meeting ID, passcode. Blank cells stay blank.
            zoom = {"location": ""}
            if e:
                zoom["zoom_url"] = e
            if g:
                zoom["meeting_id"] = g
            if h:
                zoom["passcode"] = h
            if phone:
                zoom["phone"] = phone
            m.update(zoom)
        else:
            q = e if (any(x.lower() in e.lower() for x in CITIES) or not city) else f"{e}, {city}"
            if "ut" not in q.lower().split(", ")[-1].split():
                q += ", UT"
            m.update({"location": e, "map_url": "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(q)})
        m["group_leaders"] = drop_kallas(f)
        m["notes"] = ""
        base = slug(f"{c}-{m['time_sort'] or d}-{a_}-{b}")
        seen[base] = seen.get(base, 0) + 1
        m["id"] = base if seen[base] == 1 else f"{base}-{seen[base]}"
        meetings.append(m)

    out = {
        "_comment": "Generated by scripts/xlsx_to_json.py from the meeting schedule spreadsheet. "
                    "Edit the spreadsheet and re-run, or edit carefully by hand (see CONTENT-EDITING.md).",
        "source_file": Path(a.xlsx).name,
        "source_sheet": ws.title,
        "schedule_updated": updated or dt.date.today().isoformat(),
        "count": len(meetings),
        "meetings": meetings,
    }
    Path(a.out).write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {len(meetings)} meetings to {a.out} (schedule date {out['schedule_updated']})")

    # Meetings map: look up coordinates only for in-person addresses missing from data/geocodes.json.
    # A failure here never blocks the schedule update; it is reported so it can be reviewed.
    if not a.skip_geocode:
        import subprocess
        geo = Path(__file__).resolve().parent / "geocode_meetings.py"
        cmd = [sys.executable, str(geo), "--meetings", str(a.out)]
        if a.geocodes:
            cmd += ["--cache", a.geocodes]
        rc = subprocess.run(cmd).returncode
        if rc != 0:
            print(f"WARNING: geocode_meetings.py exited with {rc}; check data/geocodes.json before committing.",
                  file=sys.stderr)


if __name__ == "__main__":
    main()
