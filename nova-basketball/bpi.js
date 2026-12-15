function mountBPI(root, rows) {
  var GRAD_YEARS = [2022, 2023, 2024, 2025, 2026];
  var BASE_POINTS = 10;
  var UNMAPPED_WEIGHT = 0.2;
  var WEIGHT_BY_KEY = {
    "ncaa division i": 1.0,
    "ncaa d1": 1.0,
    "division i": 1.0,
    "d1": 1.0,
    "ncaa division ii": 0.6,
    "ncaa d2": 0.6,
    "division ii": 0.6,
    "d2": 0.6,
    "ncaa division iii": 0.4,
    "ncaa d3": 0.4,
    "division iii": 0.4,
    "d3": 0.4,
    "naia": 0.4,
    "njcaa": 0.2,
    "njcaa/juco": 0.2,
    "cccaa/juco": 0.2,
    "juco": 0.2,
    "junior college": 0.2
  };
  var BOYS_COLOR = "#0C447C";
  var GIRLS_COLOR = "#E89084";
  var TIER_TICKS = [
    [0, "D1 (Top)"], [1, "D1 (Middle)"], [2, "D1 (Lower)"],
    [4, "D2 (Top)"], [5, "D2 (Middle)"], [6, "D2 (Lower)"],
    [8, "D3 (Top)"], [9, "D3 (Middle)"], [10, "D3 (Lower)"],
    [11, "D3 (unbanded)"], [12, "NJCAA/CCCAA"], [13, "NAIA"],
    [14, "NCCAA/USCAA"], [15, "Prep"], [16, "Overseas"]
  ];

  function normalizeText(value) {
    return String(value == null ? "" : value).trim().toLowerCase().replace(/\s+/g, " ");
  }
  function divisionWeight(classification) {
    var key = normalizeText(classification).replace(/[.]/g, "");
    if (!key) return UNMAPPED_WEIGHT;
    if (Object.prototype.hasOwnProperty.call(WEIGHT_BY_KEY, key)) return WEIGHT_BY_KEY[key];
    if (key.indexOf("division i") !== -1 && key.indexOf("ii") === -1 && key.indexOf("iii") === -1) return 1.0;
    if (/\bdivision\s*ii\b/.test(key) && key.indexOf("iii") === -1) return 0.6;
    if (/\bdivision\s*iii\b/.test(key)) return 0.4;
    if (/\bnaia\b/.test(key)) return 0.4;
    if (/\bnjcaa\b/.test(key) || /\bjuco\b/.test(key) || key.indexOf("junior college") !== -1) return 0.2;
    return UNMAPPED_WEIGHT;
  }
  function emptyBucket() {
    return { n: 0, total: 0, avg: 0, d1: 0, d2: 0, d3: 0, other: 0, placements: [] };
  }
  function summarize(data) {
    var yearSet = {};
    GRAD_YEARS.forEach(function (y) { yearSet[y] = true; });
    var groups = { boys: emptyBucket(), girls: emptyBucket() };
    data.forEach(function (row) {
      if (!row || !yearSet[Number(row.gradYear)]) return;
      var gender = normalizeText(row.gender) === "girls" ? "girls" : "boys";
      var points = BASE_POINTS * divisionWeight(row.classification || row.division);
      var x = Number(row.x);
      var y = Number(row.y);
      var bucket = groups[gender];
      bucket.n += 1;
      bucket.total += points;
      var div = String(row.divGroup || "");
      if (div === "D1") bucket.d1 += 1;
      else if (div === "D2") bucket.d2 += 1;
      else if (div === "D3") bucket.d3 += 1;
      else bucket.other += 1;
      bucket.placements.push({
        gender: gender,
        gradYear: Number(row.gradYear),
        college: row.college || "",
        classification: row.classification || row.division || "",
        divGroup: row.divGroup || "Other",
        x: isFinite(x) ? x : null,
        y: isFinite(y) ? y : null,
        points: points
      });
    });
    ["boys", "girls"].forEach(function (g) {
      groups[g].avg = groups[g].total / GRAD_YEARS.length;
    });
    return groups;
  }

  function formatScore(n) {
    if (n == null || !isFinite(n)) return "0";
    var rounded = Math.round(n * 10) / 10;
    var raw = rounded === Math.round(n) ? String(Math.round(n)) : rounded.toFixed(1);
    var parts = raw.split(".");
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    return parts.join(".");
  }
  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function hashStr(s) {
    var h = 0;
    for (var i = 0; i < s.length; i++) { h = ((h << 5) - h) + s.charCodeAt(i); h |= 0; }
    return h;
  }
  function jitterFor(seed, axis) {
    var h = hashStr(seed + axis);
    return (((h % 1000) + 1000) % 1000) / 1000 - 0.5;
  }

  var svgNS = "http://www.w3.org/2000/svg";
  var margin = { top: 20, right: 36, bottom: 60, left: 190 };
  var width = 1040, height = 640;
  var plotW = width - margin.left - margin.right;
  var plotH = height - margin.top - margin.bottom;
  var xMin = 1, xMax = 400, yMin = -0.6, yMax = 16.6;
  function xScale(v) { return margin.left + (1 - (v - xMin) / (xMax - xMin)) * plotW; }
  function yScale(v) { return margin.top + (v - yMin) / (yMax - yMin) * plotH; }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function el(tag, attrs) {
    var node = document.createElementNS(svgNS, tag);
    for (var k in attrs) node.setAttribute(k, attrs[k]);
    return node;
  }
  function field(name) { return root.querySelector('[data-field="' + name + '"]'); }
  function mixChips(bucket) {
    return [
      { n: bucket.d1, l: "D1" },
      { n: bucket.d2, l: "D2" },
      { n: bucket.d3, l: "D3" },
      { n: bucket.other, l: "Other" }
    ].map(function (c) { return "<span>" + c.n + " " + c.l + "</span>"; }).join("");
  }

  var summary = summarize(rows);
  var boys = summary.boys;
  var girls = summary.girls;
  field("boys-score").textContent = formatScore(boys.avg);
  field("girls-score").textContent = formatScore(girls.avg);
  field("boys-n").textContent = boys.n + " placements";
  field("girls-n").textContent = girls.n + " placements";
  field("boys-mix").innerHTML = mixChips(boys);
  field("girls-mix").innerHTML = mixChips(girls);
  var lead = field("lead");
  if (girls.d1 > boys.d1 && boys.n > girls.n) {
    lead.textContent = "Nearly even. Girls send more to D1 (" + girls.d1 + " vs " + boys.d1 + "). Boys produce more volume (" + boys.n + " vs " + girls.n + "), mostly D3.";
  } else if (Math.abs(boys.avg - girls.avg) < 5) {
    lead.textContent = "Nearly even over five years.";
  } else if (boys.avg > girls.avg) {
    lead.textContent = "Boys pipeline slightly ahead on volume-weighted production.";
  } else {
    lead.textContent = "Girls pipeline slightly ahead on volume-weighted production.";
  }

  var svg = root.querySelector(".chart");
  svg.innerHTML = "";
  var xTicks = [xMin];
  for (var t = 50; t <= xMax; t += 50) xTicks.push(t);
  xTicks.forEach(function (gx) {
    svg.appendChild(el("line", { x1: xScale(gx), x2: xScale(gx), y1: margin.top, y2: margin.top + plotH, class: "grid-line" }));
    svg.appendChild(el("text", { x: xScale(gx), y: margin.top + plotH + 18, class: "axis-label", "text-anchor": "middle" })).textContent = gx;
  });
  var lastGroup = null;
  TIER_TICKS.forEach(function (pair) {
    var groupPrefix = pair[1].split(" ")[0];
    svg.appendChild(el("line", {
      x1: margin.left, x2: margin.left + plotW, y1: yScale(pair[0]), y2: yScale(pair[0]),
      class: groupPrefix !== lastGroup ? "group-line" : "grid-line"
    }));
    svg.appendChild(el("text", { x: margin.left - 12, y: yScale(pair[0]) + 4, class: "axis-label", "text-anchor": "end" })).textContent = pair[1];
    lastGroup = groupPrefix;
  });
  svg.appendChild(el("line", { x1: margin.left, x2: margin.left, y1: margin.top, y2: margin.top + plotH, class: "axis-line" }));
  svg.appendChild(el("line", { x1: margin.left, x2: margin.left + plotW, y1: margin.top + plotH, y2: margin.top + plotH, class: "axis-line" }));
  svg.appendChild(el("text", { x: margin.left + plotW / 2, y: height - 14, class: "axis-title", "text-anchor": "middle" })).textContent = "VA rank  →  better-ranked to the right";
  var yTitle = el("text", {
    x: 14, y: margin.top + plotH / 2, class: "axis-title", "text-anchor": "middle",
    transform: "rotate(-90 14 " + (margin.top + plotH / 2) + ")"
  });
  yTitle.textContent = "College placement tier";
  svg.appendChild(yTitle);

  var dotsGroup = el("g");
  boys.placements.concat(girls.placements).forEach(function (d) {
    if (d.x == null || d.y == null) return;
    var seed = d.gender + "|" + d.college + "|" + d.gradYear + "|" + d.x + "|" + d.y;
    var dot = el("circle", {
      cx: xScale(clamp(d.x + jitterFor(seed, "x") * 3, xMin, xMax)),
      cy: yScale(d.y + jitterFor(seed, "y") * 0.28),
      r: 5.2,
      fill: d.gender === "girls" ? GIRLS_COLOR : BOYS_COLOR,
      class: "dot " + d.gender,
      tabindex: "0",
      role: "img",
      "aria-label": (d.gender === "girls" ? "Girls" : "Boys") + " placement, " + d.classification + ", class of " + d.gradYear
    });
    dot.addEventListener("pointerenter", function (ev) { showTooltip(ev, d); });
    dot.addEventListener("pointermove", moveTooltip);
    dot.addEventListener("pointerleave", hideTooltip);
    dot.addEventListener("click", function (ev) { ev.stopPropagation(); showTooltip(ev, d); });
    dot.addEventListener("focus", function (ev) { showTooltip(ev, d, true); });
    dot.addEventListener("blur", hideTooltip);
    dotsGroup.appendChild(dot);
  });
  svg.appendChild(dotsGroup);

  var tooltip = root.querySelector(".rec-tooltip");
  var chartWrap = root.querySelector(".chart-wrap");
  function showTooltip(ev, d, keyboardEvent) {
    tooltip.innerHTML =
      "<strong>" + (d.gender === "girls" ? "Girls pipeline" : "Boys pipeline") + "</strong>" +
      escapeHtml(d.college) + "<br>" +
      escapeHtml(d.classification) + " · " + formatScore(d.points) + " BPI points<br>" +
      "Class of " + d.gradYear;
    tooltip.classList.add("visible");
    if (keyboardEvent) {
      var rect = ev.target.getBoundingClientRect();
      var wrapRect = chartWrap.getBoundingClientRect();
      positionTooltip(rect.left - wrapRect.left + rect.width / 2, rect.top - wrapRect.top);
    } else {
      moveTooltip(ev);
    }
  }
  function moveTooltip(ev) {
    var rect = chartWrap.getBoundingClientRect();
    positionTooltip(ev.clientX - rect.left, ev.clientY - rect.top - 10);
  }
  function positionTooltip(x, y) {
    var wrapRect = chartWrap.getBoundingClientRect();
    var tw = tooltip.offsetWidth || 180;
    var th = tooltip.offsetHeight || 90;
    tooltip.style.left = clamp(x, tw / 2 + 4, wrapRect.width - tw / 2 - 4) + "px";
    tooltip.style.top = clamp(y, th + 4, wrapRect.height - 4) + "px";
    tooltip.style.transform = "translate(-50%, -100%)";
  }
  function hideTooltip() { tooltip.classList.remove("visible"); }
  document.addEventListener("click", function (ev) {
    if (!root.contains(ev.target)) return;
    if (!ev.target.closest || !ev.target.closest(".dot")) hideTooltip();
  });
}
