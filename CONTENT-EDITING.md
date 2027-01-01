# Content editing guide

Plain static site: HTML + one CSS file + one small JS file. **No build step.** Cloudflare Pages
deploys every push to `main` to https://healinginaf.com/ (about 1 minute).

Rule of thumb: **edit data files, not code.** All JSON must stay valid. Run
`python3 -m json.tool data/<file>.json` before committing.

| What | Where | Notes |
|---|---|---|
| Meeting schedule (all meetings) | `data/meetings.json` | Generated from the spreadsheet; see below. |
| "Schedule last updated" date | `data/meetings.json` → `schedule_updated` (YYYY-MM-DD) | The Drive file's **modifiedTime**, converted to America/Denver (pass it with `--updated`). Not the date typed inside the sheet. |
| Notes on a meeting (e.g. "No meeting on holidays") | `data/meetings.json` → that meeting's `notes` | Shown under the meeting. Re-running the script clears notes, so re-add them. |
| Show/hide group leader names on the schedule | `data/site.json` → `show_group_leaders` (true/false) | Off by default. |
| Announcement banner (all pages) | `data/site.json` → `announcement` | Use `""` for no banner. Example: `"No meetings Thursday, Nov 26 (Thanksgiving)."` |
| Site name, menu, footer, Church links in the menu | `data/site.json` | `church_links` = Listen to a Meeting / Help for Spouses and Families / Help for Individuals. |
| Contact cards (Olsens) | `data/contacts.json` | Blank `phone` shows "coming soon". Leave `email` blank to hide the email row. Only publish details the person approved. |
| Resource links and video cards | `data/resources.json` | Official Church URLs only. Video images live in `assets/img/`. |
| Home page text | `index.html` | Between `EDITABLE PAGE CONTENT START/END` comments. |
| Overview of ARP | `overview.html` | From Elder Olsen's **Addiction Recovery Program Overview.docx** (emailed 2026-10-26). |
| What to Expect / Newcomer | `what-to-expect.html` | From Elder Olsen's **Newcomer to 12 Step.pdf** (emailed 2026-10-26), plus the meeting outline and official ARP tips. |
| About (purpose, number of missionaries) | `about.html` | "50 service missionaries" comes from Elder Olsen's Overview doc. |
| Contact page intro | `contact.html` | Cards themselves come from `data/contacts.json`. |
| Styles | `assets/css/site.css` | |
| Header/footer/schedule/contact/resource rendering | `assets/js/site.js` | Code; change only when needed. |

## Zoom details are published from the spreadsheet

Zoom join links, meeting IDs, passcodes, and the call-in number **are** published on the Schedule
page. They come from Elder Olsen's meeting schedule spreadsheet (the same file
`scripts/xlsx_to_json.py` reads). On Zoom rows, column E is the join link, column G is the meeting
ID, and column H is the passcode. The call-in number is the phone number written in the sheet
(for example the "call 253-…" line). Values are copied as written. If a cell is blank, that field
is left blank on the site.

Do not type Zoom codes into page HTML. Re-run the converter after the sheet changes. Each Zoom
card shows a **Join on Zoom** button when a link is present, the Meeting ID, the Passcode, and a
tap-to-call link for the call-in number when those values are present.

## Links to the Church's call-in meetings (Zoom meetings)

Each Zoom / phone meeting on the Schedule page has a link, "Call-in meeting details on the Church's
site", that opens the matching call-in meeting on the Church's official meeting finder in a new tab.
The link itself contains no codes; the Church's page shows the call-in details.

The links live in `data/zoom-links.json`, **not** in `data/meetings.json`, so the weekly spreadsheet
sync (which regenerates `meetings.json`) never removes them. They sit under the Zoom join details
on each card. `assets/js/site.js` matches each link to a Zoom meeting by `day` + `time_sort` +
`audience` when the page loads.

- `general_url` is the Church's call-in listing for American Fork, UT (phone/video meetings).
- Each entry in `links` has a `url`. Use the meeting's own page on the Church site, in the stable form
  `...?id=<parent id>&selectedType=phone` (the parent id stays the same from week to week). Do **not**
  use `meetingId=<number>`: that number belongs to one week's occurrence. If the meeting's own page
  doesn't open reliably, use `general_url`.
- A Zoom meeting with no matching entry (for example a new one added to the sheet) links to
  `general_url`. If a Zoom meeting moves to a different day or time in the sheet, update its entry
  here to match.
- Only URLs on `https://addictionrecovery.churchofjesuschrist.org/` are used.

## Updating the schedule from the spreadsheet

**Source of truth:** Elder Randy Olsen's live spreadsheet **"Meeting Schedule - AF ARP 10-5-26.xlsx"**
(Google Drive file id `1Pi_yt9pXG-EfyyaJhMvBVvvCg03-QfiO`, owner randyolsen777@gmail.com).
The temporary copy shared earlier by jwarner7 is retired; do not use it. Never use the old
"American Fork ARP Meeting Schedule" PDF.

1. Download the live spreadsheet above as .xlsx from Google Drive.
2. `pip install openpyxl` (once)
3. Note the file's Drive **modifiedTime** (Drive file metadata, e.g. `2026-10-30T16:50:55Z`).
4. `python3 scripts/xlsx_to_json.py "Meeting Schedule - AF ARP 10-5-26.xlsx" --updated 2026-10-30T16:50:55Z`
   (use the real modifiedTime; the script converts it to the America/Denver date shown as
   "Schedule last updated". A plain `YYYY-MM-DD` Denver date also works.)
5. Review `git diff data/meetings.json`. Check the count and any changed times/addresses. Then commit and push.

The script reads only the **"Regular"** sheet (or the first sheet). It refuses a "With Facilitators"
sheet, because that sheet lists participant first names that must never be published. Addresses and
other values are copied from the sheet exactly as written (whitespace tidied only). Do not correct
or complete addresses in the script or in `meetings.json`; any change must be made in the
spreadsheet itself. Map links may still append the city from the meeting name if the address has
no city, plus ", UT", so the pin can be found—this does not change the published address text.
The converter also drops the name **Kallas** from `group_leaders` (Jake asked that this name stay
off the site). Other leader names on the same row are kept. If the sheet still lists Kallas, do
not add that name back by hand.

## Meetings map (Schedule page)

The Schedule page has a **"View all meetings on a map"** button that opens a large map window
(Leaflet with OpenStreetMap tiles, loaded only when opened). Each in-person location has one marker;
clicking it shows every meeting at that building (day, time, meeting name, type, who it's for,
the address exactly as written in the sheet, and a "Get directions" link that uses the same Google
Maps link as the meeting card). Zoom / phone meetings are never shown on the map.

Marker positions come from `data/geocodes.json`, keyed by the address exactly as written in the
sheet. `scripts/xlsx_to_json.py` runs `scripts/geocode_meetings.py` automatically after it writes
`meetings.json`. That script looks up **only addresses missing from the cache** with OpenStreetMap
Nominatim (at most one request per second), using the same lookup text as the Google Maps links
(city and ", UT" appended for the lookup only). Results outside Utah County are rejected. If an
address can't be placed reliably it is not cached, a warning is printed, and the map lists that
address under the map instead of putting a wrong pin on it.

After each sync:

- Run `python3 scripts/geocode_meetings.py --check` (no network). It exits with 1 if an in-person
  address has no coordinates.
- If needed, run `python3 scripts/geocode_meetings.py` by hand, or use `--skip-geocode` on the
  converter to skip the lookup.
- Review `git diff data/geocodes.json` and commit it together with `data/meetings.json`.

## Editing one meeting by hand

Each meeting in `data/meetings.json` looks like this:

```json
{
  "name": "American Fork - General Addiction",
  "focus": "General Addiction",
  "type": "General Addiction",          // section in the spreadsheet; used by the "Meeting type" filter
  "format": "in-person",                // "in-person" or "zoom"
  "audience": "Men & Women",            // used by the "Who it's for" filter
  "day": "Monday",                      // full weekday name
  "time": "Noon",                       // shown as written
  "time_sort": "12:00",                 // 24h, for sorting only
  "location": "240 S Center St, American Fork",
  "map_url": "https://www.google.com/maps/search/?api=1&query=...",
  "zoom_url": "", "meeting_id": "", "passcode": "", "phone": "",   // Zoom meetings only; from the sheet
  "group_leaders": "Swasey/Tucker",
  "notes": "",
  "id": "monday-12-00-american-fork-general-addiction-men-women"
}
```

To remove a meeting, delete its `{ ... }` block (mind the commas). Also update `count`.

## Not public

There is no admin page or login. Changes are made by editing these files (by hand or by the
email-driven bot) and pushing to `main`.
