function mountRecruitment(root, data, options) {
  var TIER_TICKS = [[0, "D1 (Top)"], [1, "D1 (Middle)"], [2, "D1 (Lower)"], [4, "D2 (Top)"], [5, "D2 (Middle)"], [6, "D2 (Lower)"], [8, "D3 (Top)"], [9, "D3 (Middle)"], [10, "D3 (Lower)"], [11, "D3 (unbanded)"], [12, "NJCAA/CCCAA"], [13, "NAIA"], [14, "NCCAA/USCAA"], [15, "Prep"], [16, "Overseas"]];
  var GRAD_YEARS = [2022, 2023, 2024, 2025, 2026];
  var DIV_COLORS = { D1: "#D85A30", D2: "#0C447C", D3: "#2E7D46", Other: "#7B4FA8" };
  var DIV_LABELS = { D1: "NCAA Division I", D2: "NCAA Division II", D3: "NCAA Division III", Other: "Other (NAIA / JUCO / Prep / Overseas)" };
  var DIV_SHORT = { D1: "D1", D2: "D2", D3: "D3", Other: "Other" };
  var POSITIONS = ["G", "F", "C"];
  var POSITION_LABELS = { G: "Guard", F: "Forward", C: "Center" };
  var usePosition = !!options.positions;
  var useHeight = !!options.height;

  var heightValues = data.map(function (d) { return d.heightIn; }).filter(function (n) { return typeof n === "number"; });
  var HEIGHT_MIN = heightValues.length ? Math.min.apply(null, heightValues) : 60;
  var HEIGHT_MAX = heightValues.length ? Math.max.apply(null, heightValues) : 90;

  function inchesToLabel(inches) {
    var ft = Math.floor(inches / 12);
    var inch = inches % 12;
    return ft + "'" + inch + '"';
  }

  var state = {
    years: new Set(GRAD_YEARS),
    divs: new Set(["D1", "D2", "D3", "Other"]),
    positions: new Set(POSITIONS),
    heightMin: HEIGHT_MIN,
    heightMax: HEIGHT_MAX,
    hsQuery: "",
    collegeQuery: ""
  };

  function hashStr(s) {
    var h = 0;
    for (var i = 0; i < s.length; i++) { h = (h << 5) - h + s.charCodeAt(i); h |= 0; }
    return h;
  }
  function jitterFor(player, axis) {
    var h = hashStr(player + axis);
    var frac = ((h % 1000) + 1000) % 1000 / 1000;
    return (frac - 0.5);
  }

  var svgNS = "http://www.w3.org/2000/svg";
  var svg = root.querySelector(".chart");
  var margin = { top: 20, right: 30, bottom: 60, left: 190 };
  var width = 1040, height = 640;
  var plotW = width - margin.left - margin.right;
  var plotH = height - margin.top - margin.bottom;
  var xMin = 1, xMax = options.xMax;
  var yMin = -0.6, yMax = 16.6;

  function xScale(v) {
    var t = (v - xMin) / (xMax - xMin);
    return margin.left + (1 - t) * plotW;
  }
  function yScale(v) { return margin.top + (v - yMin) / (yMax - yMin) * plotH; }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function el(tag, attrs) {
    var e = document.createElementNS(svgNS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }

  svg.setAttribute("aria-label", options.chartLabel);

  function buildStaticChrome() {
    svg.innerHTML = "";
    var xTicks = [xMin];
    for (var t = 50; t <= xMax; t += 50) xTicks.push(t);
    xTicks.forEach(function (gx) {
      svg.appendChild(el("line", { x1: xScale(gx), x2: xScale(gx), y1: margin.top, y2: margin.top + plotH, class: "grid-line" }));
      svg.appendChild(el("text", { x: xScale(gx), y: margin.top + plotH + 18, class: "axis-label", "text-anchor": "middle" })).textContent = gx;
    });
    var lastGroup = null;
    TIER_TICKS.forEach(function (pair) {
      var yv = pair[0], label = pair[1];
      var groupPrefix = label.split(" ")[0];
      svg.appendChild(el("line", { x1: margin.left, x2: margin.left + plotW, y1: yScale(yv), y2: yScale(yv), class: groupPrefix !== lastGroup ? "group-line" : "grid-line" }));
      svg.appendChild(el("text", { x: margin.left - 12, y: yScale(yv) + 4, class: "axis-label", "text-anchor": "end" })).textContent = label;
      lastGroup = groupPrefix;
    });
    svg.appendChild(el("line", { x1: margin.left, x2: margin.left, y1: margin.top, y2: margin.top + plotH, class: "axis-line" }));
    svg.appendChild(el("line", { x1: margin.left, x2: margin.left + plotW, y1: margin.top + plotH, y2: margin.top + plotH, class: "axis-line" }));
    svg.appendChild(el("text", { x: margin.left + plotW / 2, y: height - 14, class: "axis-title", "text-anchor": "middle" })).textContent = options.xAxis;
    var yTitle = el("text", { x: 14, y: margin.top + plotH / 2, class: "axis-title", "text-anchor": "middle", transform: "rotate(-90 14 " + (margin.top + plotH / 2) + ")" });
    yTitle.textContent = "College Placement Tier";
    svg.appendChild(yTitle);
  }

  var dotsGroup = el("g", { class: "dots" });
  var noResultsText = el("text", { x: margin.left + plotW / 2, y: margin.top + plotH / 2, class: "no-results", "text-anchor": "middle" });
  noResultsText.textContent = "No players match the current filters.";
  noResultsText.style.display = "none";

  function shapePath(cx, cy, r) {
    return el("circle", { cx: cx, cy: cy, r: r });
  }

  function buildDots() {
    dotsGroup.innerHTML = "";
    data.forEach(function (d, i) {
      var jx = jitterFor(d.player, "x") * 3;
      var jy = jitterFor(d.player, "y") * 0.28;
      var xv = clamp(d.x + jx, xMin, xMax);
      var shape = shapePath(xScale(xv), yScale(d.y + jy), 6);
      shape.setAttribute("fill", DIV_COLORS[d.divGroup] || "#7B4FA8");
      shape.setAttribute("class", "dot");
      shape.setAttribute("data-index", i);
      shape.setAttribute("tabindex", "0");
      shape.setAttribute("role", "button");
      shape.setAttribute("aria-label", d.ttName + ", " + d.ttHS + ", " + d.ttStateRank + ", " + d.ttCollege + (d.ttMasseyRank ? ", " + d.ttMasseyRank : "") + (d.note ? ". Note: " + d.note : ""));
      shape.addEventListener("pointerenter", function (ev) { showTooltip(ev, d); });
      shape.addEventListener("pointermove", function (ev) { moveTooltip(ev); });
      shape.addEventListener("pointerleave", hideTooltip);
      shape.addEventListener("click", function (ev) { ev.stopPropagation(); showTooltip(ev, d); });
      shape.addEventListener("focus", function (ev) { showTooltip(ev, d, true); });
      shape.addEventListener("blur", hideTooltip);
      shape.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape") { hideTooltip(); shape.blur(); }
      });
      dotsGroup.appendChild(shape);
    });
    svg.appendChild(dotsGroup);
    svg.appendChild(noResultsText);
  }

  function matches(d) {
    if (!state.years.has(d.gradYear)) return false;
    if (!state.divs.has(d.divGroup)) return false;
    if (usePosition && !(d.posBuckets || []).some(function (p) { return state.positions.has(p); })) return false;
    if (useHeight && (d.heightIn < state.heightMin || d.heightIn > state.heightMax)) return false;
    if (state.hsQuery && d.hs.toLowerCase().indexOf(state.hsQuery) === -1) return false;
    if (state.collegeQuery && (d.college || "").toLowerCase().indexOf(state.collegeQuery) === -1) return false;
    return true;
  }

  function applyFilters() {
    var visible = 0;
    dotsGroup.querySelectorAll(".dot").forEach(function (s) {
      var d = data[parseInt(s.getAttribute("data-index"), 10)];
      if (matches(d)) {
        s.classList.remove("dimmed");
        s.setAttribute("tabindex", "0");
        visible++;
      } else {
        s.classList.add("dimmed");
        s.setAttribute("tabindex", "-1");
        if (document.activeElement === s) s.blur();
      }
    });
    hideTooltip();
    noResultsText.style.display = visible === 0 ? "block" : "none";
    root.querySelector(".rec-count").textContent = "Showing " + visible + " of " + data.length + " players";
  }

  var tooltip = root.querySelector(".rec-tooltip");
  var chartWrap = root.querySelector(".chart-wrap");

  function escapeHtml(s) {
    var div = document.createElement("div");
    div.textContent = s;
    return div.innerHTML;
  }

  function showTooltip(ev, d, keyboardEvent) {
    var hsFlag = d.hsUnresolved ? ' <span class="flag">†</span>' : "";
    var masseyLine = d.ttMasseyRank ? escapeHtml(d.ttMasseyRank) : '<span class="muted">Not matched to a Massey-ranked program</span>';
    var hpLine = d.ttHeightPos ? escapeHtml(d.ttHeightPos) + "<br>" : "";
    var noteMarker = d.note ? ' <span class="note-marker" title="Has a context note">ⓘ</span>' : "";
    var noteLine = d.note ? '<span class="note-line">' + escapeHtml(d.note) + "</span>" : "";
    tooltip.classList.toggle("wide", !!d.note);
    tooltip.innerHTML =
      "<strong>" + escapeHtml(d.ttName) + noteMarker + "</strong>" +
      escapeHtml(d.ttHS) + hsFlag + "<br>" +
      hpLine +
      escapeHtml(d.ttStateRank) + "<br>" +
      escapeHtml(d.ttCollege) + "<br>" +
      masseyLine +
      noteLine;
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
    var tw = tooltip.offsetWidth || 174;
    var th = tooltip.offsetHeight || 90;
    var left = clamp(x, tw / 2 + 4, wrapRect.width - tw / 2 - 4);
    var top = clamp(y, th + 4, wrapRect.height - 4);
    tooltip.style.left = left + "px";
    tooltip.style.top = top + "px";
    tooltip.style.transform = "translate(-50%, -100%)";
  }

  function hideTooltip() { tooltip.classList.remove("visible"); }

  document.addEventListener("click", function (ev) {
    if (!root.contains(ev.target)) return;
    if (!ev.target.closest || !ev.target.closest(".dot")) hideTooltip();
  });

  var legendRow = root.querySelector(".legend-row");
  ["D1", "D2", "D3", "Other"].forEach(function (dv) {
    var item = document.createElement("span");
    item.className = "legend-item";
    var svgIcon = document.createElementNS(svgNS, "svg");
    svgIcon.setAttribute("width", "14");
    svgIcon.setAttribute("height", "14");
    svgIcon.setAttribute("class", "legend-shape");
    svgIcon.setAttribute("aria-hidden", "true");
    var shp = shapePath(7, 7, 5.5);
    shp.setAttribute("fill", DIV_COLORS[dv]);
    svgIcon.appendChild(shp);
    item.appendChild(svgIcon);
    var label = document.createElement("span");
    label.textContent = DIV_LABELS[dv];
    item.appendChild(label);
    legendRow.appendChild(item);
  });

  function wireToggle(button, chips, allValues, getSet, setSet) {
    button.addEventListener("click", function () {
      var current = getSet();
      var allOn = current.size === allValues.length;
      setSet(allOn ? new Set() : new Set(allValues));
      chips.querySelectorAll(".chip").forEach(function (c) {
        c.classList.toggle("active", !allOn);
        c.setAttribute("aria-pressed", (!allOn).toString());
      });
      button.textContent = allOn ? "Select all" : "Clear";
      applyFilters();
    });
  }

  var yearChips = root.querySelector(".year-chips");
  GRAD_YEARS.forEach(function (y) {
    var chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip active";
    chip.textContent = y;
    chip.setAttribute("aria-pressed", "true");
    chip.addEventListener("click", function () {
      if (state.years.has(y)) { state.years.delete(y); chip.classList.remove("active"); chip.setAttribute("aria-pressed", "false"); }
      else { state.years.add(y); chip.classList.add("active"); chip.setAttribute("aria-pressed", "true"); }
      applyFilters();
    });
    yearChips.appendChild(chip);
  });
  wireToggle(root.querySelector(".year-toggle"), yearChips, GRAD_YEARS, function () { return state.years; }, function (v) { state.years = v; });

  var divChips = root.querySelector(".div-chips");
  ["D1", "D2", "D3", "Other"].forEach(function (dv) {
    var chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip active";
    chip.textContent = DIV_SHORT[dv];
    chip.dataset.div = dv;
    chip.setAttribute("aria-pressed", "true");
    chip.addEventListener("click", function () {
      if (state.divs.has(dv)) { state.divs.delete(dv); chip.classList.remove("active"); chip.setAttribute("aria-pressed", "false"); }
      else { state.divs.add(dv); chip.classList.add("active"); chip.setAttribute("aria-pressed", "true"); }
      applyFilters();
    });
    divChips.appendChild(chip);
  });
  wireToggle(root.querySelector(".div-toggle"), divChips, ["D1", "D2", "D3", "Other"], function () { return state.divs; }, function (v) { state.divs = v; });

  var posChips = root.querySelector(".pos-chips");
  if (usePosition && posChips) {
    POSITIONS.forEach(function (pos) {
      var chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip active";
      chip.textContent = pos;
      chip.title = POSITION_LABELS[pos];
      chip.setAttribute("aria-pressed", "true");
      chip.setAttribute("aria-label", POSITION_LABELS[pos]);
      chip.addEventListener("click", function () {
        if (state.positions.has(pos)) { state.positions.delete(pos); chip.classList.remove("active"); chip.setAttribute("aria-pressed", "false"); }
        else { state.positions.add(pos); chip.classList.add("active"); chip.setAttribute("aria-pressed", "true"); }
        applyFilters();
      });
      posChips.appendChild(chip);
    });
    wireToggle(root.querySelector(".pos-toggle"), posChips, POSITIONS, function () { return state.positions; }, function (v) { state.positions = v; });
  }

  var heightMinSlider = root.querySelector(".height-min");
  var heightMaxSlider = root.querySelector(".height-max");
  var heightRangeFill = root.querySelector(".height-range");
  var heightMinLabel = root.querySelector(".height-min-label");
  var heightMaxLabel = root.querySelector(".height-max-label");

  function renderHeightSlider() {
    if (!useHeight) return;
    var lo = parseInt(heightMinSlider.value, 10);
    var hi = parseInt(heightMaxSlider.value, 10);
    if (lo > hi) { var swap = lo; lo = hi; hi = swap; }
    var span = HEIGHT_MAX - HEIGHT_MIN || 1;
    heightRangeFill.style.left = ((lo - HEIGHT_MIN) / span) * 100 + "%";
    heightRangeFill.style.width = ((hi - HEIGHT_MIN) / span) * 100 - ((lo - HEIGHT_MIN) / span) * 100 + "%";
    heightMinLabel.textContent = inchesToLabel(lo);
    heightMaxLabel.textContent = inchesToLabel(hi);
  }

  if (useHeight && heightMinSlider) {
    [heightMinSlider, heightMaxSlider].forEach(function (s) {
      s.min = HEIGHT_MIN;
      s.max = HEIGHT_MAX;
    });
    heightMinSlider.value = HEIGHT_MIN;
    heightMaxSlider.value = HEIGHT_MAX;
    function onHeightSliderInput() {
      var lo = parseInt(heightMinSlider.value, 10);
      var hi = parseInt(heightMaxSlider.value, 10);
      if (lo > hi) {
        if (this === heightMinSlider) { heightMinSlider.value = hi; lo = hi; }
        else { heightMaxSlider.value = lo; hi = lo; }
      }
      state.heightMin = lo;
      state.heightMax = hi;
      renderHeightSlider();
      applyFilters();
    }
    heightMinSlider.addEventListener("input", onHeightSliderInput);
    heightMaxSlider.addEventListener("input", onHeightSliderInput);
    renderHeightSlider();
    root.querySelector(".height-reset").addEventListener("click", function () {
      state.heightMin = HEIGHT_MIN;
      state.heightMax = HEIGHT_MAX;
      heightMinSlider.value = HEIGHT_MIN;
      heightMaxSlider.value = HEIGHT_MAX;
      renderHeightSlider();
      applyFilters();
    });
  }

  var hsSearch = root.querySelector(".hs-search");
  var collegeSearch = root.querySelector(".college-search");
  hsSearch.addEventListener("input", function () {
    state.hsQuery = hsSearch.value.trim().toLowerCase();
    applyFilters();
  });
  collegeSearch.addEventListener("input", function () {
    state.collegeQuery = collegeSearch.value.trim().toLowerCase();
    applyFilters();
  });

  root.querySelector(".reset-filters").addEventListener("click", function () {
    state.years = new Set(GRAD_YEARS);
    state.divs = new Set(["D1", "D2", "D3", "Other"]);
    state.positions = new Set(POSITIONS);
    state.heightMin = HEIGHT_MIN;
    state.heightMax = HEIGHT_MAX;
    state.hsQuery = "";
    state.collegeQuery = "";
    hsSearch.value = "";
    collegeSearch.value = "";
    root.querySelectorAll(".chip").forEach(function (c) { c.classList.add("active"); c.setAttribute("aria-pressed", "true"); });
    if (useHeight && heightMinSlider) {
      heightMinSlider.value = HEIGHT_MIN;
      heightMaxSlider.value = HEIGHT_MAX;
      renderHeightSlider();
    }
    root.querySelectorAll(".mini-toggle").forEach(function (b) {
      if (!b.classList.contains("height-reset")) b.textContent = "Clear";
    });
    applyFilters();
  });

  buildStaticChrome();
  buildDots();
  applyFilters();
}
