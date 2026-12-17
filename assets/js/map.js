/* Meetings map for the Schedule page (healinginaf.com/schedule).
   Loaded on demand by site.js the first time "View all meetings on a map" is clicked.
   Uses Leaflet (vendored in /assets/vendor/leaflet) with OpenStreetMap tiles.
   Coordinates come from /data/geocodes.json (maintained by scripts/geocode_meetings.py).
   Zoom/phone meetings are never shown on the map. Addresses are displayed exactly as
   written in the spreadsheet. */
(function () {
  "use strict";
  var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function fmtTime(raw) {
    var t = String(raw || "").trim();
    if (/^noon$/i.test(t)) return "Noon";
    var m = t.match(/^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$/i);
    if (!m) return t;
    return m[1] + ":" + (m[2] || "00") + (m[3] ? " " + m[3].toUpperCase() : "");
  }
  function safeUrl(u) { return /^https:\/\/www\.google\.com\/maps\//.test(u || "") ? u : ""; }

  function buildGroups(meetings, geocodes) {
    var cache = (geocodes && geocodes.addresses) || {};
    var groups = {}, order = [], unmapped = [], mapped = 0;
    meetings.forEach(function (m) {
      if (m.format !== "in-person" || !m.location) return;
      var g = cache[m.location];
      if (!g || typeof g.lat !== "number" || typeof g.lng !== "number") {
        if (unmapped.indexOf(m.location) < 0) unmapped.push(m.location);
        return;
      }
      // Same building = same coordinates (about 1 m), so differently written addresses of one
      // building share a single marker.
      var key = g.lat.toFixed(5) + "," + g.lng.toFixed(5);
      if (!groups[key]) { groups[key] = { lat: g.lat, lng: g.lng, meetings: [] }; order.push(key); }
      groups[key].meetings.push(m);
      mapped++;
    });
    var list = order.map(function (k) {
      var grp = groups[k];
      grp.meetings.sort(function (a, b) {
        return DAYS.indexOf(a.day) - DAYS.indexOf(b.day) ||
          (a.time_sort || "99").localeCompare(b.time_sort || "99") || a.name.localeCompare(b.name);
      });
      return grp;
    });
    return { groups: list, unmapped: unmapped, mapped: mapped };
  }

  function popupHTML(grp) {
    // Group the meetings at this marker by their exact address text.
    var addrs = [], byAddr = {};
    grp.meetings.forEach(function (m) {
      if (!byAddr[m.location]) { byAddr[m.location] = []; addrs.push(m.location); }
      byAddr[m.location].push(m);
    });
    var n = grp.meetings.length;
    var html = '<div class="map-popup"><p class="map-popup-count">' + n + (n === 1 ? " meeting" : " meetings") + " at this location</p>";
    addrs.forEach(function (addr) {
      var ms = byAddr[addr];
      html += '<p class="map-popup-addr">' + esc(addr) + "</p><ul class=\"map-popup-list\">";
      ms.forEach(function (m) {
        html += "<li><strong>" + esc(m.day) + " " + esc(fmtTime(m.time)) + "</strong>" +
          '<span class="map-popup-name">' + esc(m.name) + "</span>" +
          '<span class="map-popup-meta">' + esc(m.type) + (m.audience ? " · " + esc(m.audience) : "") + "</span></li>";
      });
      html += "</ul>";
      var dir = safeUrl(ms[0].map_url);
      if (dir) {
        html += '<p class="map-popup-dir"><a href="' + esc(dir) + '" target="_blank" rel="noopener" aria-label="Get directions to ' +
          esc(addr) + ' (opens Google Maps)">Get directions ↗</a></p>';
      }
    });
    return html + "</div>";
  }

  function pinIcon(count) {
    return L.divIcon({
      className: "map-pin-wrap",
      html: '<span class="map-pin"><span class="map-pin-dot"></span>' +
        (count > 1 ? '<span class="map-pin-count" aria-hidden="true">' + count + "</span>" : "") + "</span>",
      iconSize: [34, 44],
      iconAnchor: [17, 42],
      popupAnchor: [0, -40]
    });
  }

  function init(opts) {
    var modal = opts.modal, container = opts.mapEl, statusEl = opts.statusEl, noteEl = opts.noteEl;
    var data = buildGroups(opts.meetings, opts.geocodes);
    var map = null, markers = [];

    map = L.map(container, { scrollWheelZoom: true, tap: true });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors'
    }).addTo(map);

    var bounds = [];
    data.groups.forEach(function (grp) {
      var n = grp.meetings.length;
      var label = grp.meetings.map(function (m) { return m.location; }).filter(function (v, i, a) { return a.indexOf(v) === i; }).join("; ") +
        ": " + n + (n === 1 ? " meeting" : " meetings");
      var mk = L.marker([grp.lat, grp.lng], { icon: pinIcon(n), title: label, alt: label, keyboard: true });
      mk.bindPopup(popupHTML(grp), {
        maxWidth: Math.min(320, Math.max(220, window.innerWidth - 70)),
        minWidth: Math.min(220, window.innerWidth - 70),
        autoPanPaddingTopLeft: [10, 10],
        autoPanPaddingBottomRight: [10, 10]
      });
      mk.addTo(map);
      markers.push(mk);
      bounds.push([grp.lat, grp.lng]);
    });

    function fit() {
      if (bounds.length > 1) map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
      else if (bounds.length === 1) map.setView(bounds[0], 15);
      else map.setView([40.3769, -111.7958], 12);
    }
    fit();

    statusEl.textContent = data.mapped + " in-person meetings at " + data.groups.length +
      (data.groups.length === 1 ? " location" : " locations") + ". Tap a marker to see meeting details.";
    if (data.unmapped.length) {
      noteEl.hidden = false;
      noteEl.textContent = "Not shown on the map (see the list below for details): " + data.unmapped.join("; ");
    } else {
      noteEl.hidden = true;
    }

    return {
      refresh: function () { map.invalidateSize(); fit(); },
      markerCount: markers.length,
      openPopup: function (i) { if (markers[i]) markers[i].openPopup(); }
    };
  }

  window.ARPMeetingsMap = { init: init };
})();
