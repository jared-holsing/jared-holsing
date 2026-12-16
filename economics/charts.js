(function () {
  var TABS = [
    { id: "prices", label: "Prices" },
    { id: "jobs", label: "Jobs" },
    { id: "pay", label: "Pay and output" },
    { id: "markets", label: "Markets and debt" }
  ];
  var RANGES = [
    { id: "5", years: 5, label: "5" },
    { id: "10", years: 10, label: "10" },
    { id: "15", years: 15, label: "15" },
    { id: "20", years: 20, label: "20" },
    { id: "30", years: 30, label: "30" },
    { id: "40", years: 40, label: "40" },
    { id: "50", years: 50, label: "50" },
    { id: "all", years: null, label: "All" }
  ];
  var MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
  ];

  var state = { tab: "prices", range: "all", data: null };

  var tabsEl = document.getElementById("tabs");
  var rangesEl = document.getElementById("ranges");
  var panelsEl = document.getElementById("panels");
  var statusEl = document.getElementById("econ-status");
  var leadEl = document.getElementById("econ-lead");
  var controlsEl = document.getElementById("econ-controls");

  function stamp(iso) {
    return Date.parse(iso + "T00:00:00Z");
  }

  function formatWhen(iso, fiscal) {
    var parts = iso.split("-");
    if (fiscal) return "FY " + parts[0];
    return MONTHS[Number(parts[1]) - 1] + " " + parts[0];
  }

  function formatUpdated(iso) {
    var parts = iso.split("-");
    return MONTHS[Number(parts[1]) - 1] + " " + Number(parts[2]) + ", " + parts[0];
  }

  function formatValue(value, decimals) {
    return value.toLocaleString("en-US", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals
    });
  }

  function visiblePoints(series) {
    var points = series.points;
    var chosen = RANGES.filter(function (item) { return item.id === state.range; })[0];
    if (!chosen.years) return points;
    var end = stamp(points[points.length - 1][0]);
    var start = end - chosen.years * 365.25 * 24 * 60 * 60 * 1000;
    var sliced = points.filter(function (point) { return stamp(point[0]) >= start; });
    return sliced.length ? sliced : points.slice(-2);
  }

  function niceTicks(min, max) {
    var span = max - min || 1;
    var step = Math.pow(10, Math.floor(Math.log10(span / 4)));
    var error = span / 4 / step;
    if (error >= 7.5) step *= 10;
    else if (error >= 3.5) step *= 5;
    else if (error >= 1.5) step *= 2;
    var ticks = [];
    var first = Math.ceil(min / step) * step;
    for (var value = first; value <= max + step * 0.01; value += step) ticks.push(value);
    if (ticks.length < 2) ticks = [min, max];
    return ticks;
  }

  function yearLabels(points, xOf) {
    var first = stamp(points[0][0]);
    var last = stamp(points[points.length - 1][0]);
    var y0 = Number(points[0][0].slice(0, 4));
    var y1 = Number(points[points.length - 1][0].slice(0, 4));
    var spanYears = Math.max((last - first) / (365.25 * 24 * 60 * 60 * 1000), 1);
    var minGap = 60;
    var rough = Math.max(1, Math.ceil(spanYears / 10));
    var steps = [1, 2, 5, 10, 20, 25, 50];
    var step = steps[steps.length - 1];
    for (var n = 0; n < steps.length; n++) {
      if (steps[n] >= rough) { step = steps[n]; break; }
    }
    var candidates = [];
    var year = Math.ceil(y0 / step) * step;
    for (; year <= y1; year += step) {
      var iso = year + "-01-01";
      var time = stamp(iso);
      if (time < first || time > last) continue;
      candidates.push({ year: year, xx: xOf(iso) });
    }
    var startX = xOf(points[0][0]);
    if (!candidates.length || candidates[0].xx - startX >= minGap) {
      candidates.unshift({ year: y0, xx: startX });
    }
    if (!candidates.length || candidates[candidates.length - 1].year !== y1) {
      candidates.push({ year: y1, xx: xOf(points[points.length - 1][0]) });
    }
    var kept = [];
    for (var i = candidates.length - 1; i >= 0; i--) {
      if (!kept.length || kept[0].xx - candidates[i].xx >= minGap) kept.unshift(candidates[i]);
    }
    return kept;
  }

  function draw(svg, series, points) {
    var width = 720;
    var height = 300;
    var pad = { left: 62, right: 14, top: 12, bottom: 30 };
    var plotWidth = width - pad.left - pad.right;
    var plotHeight = height - pad.top - pad.bottom;
    var values = points.map(function (point) { return point[1]; });
    var low = Math.min.apply(null, values);
    var high = Math.max.apply(null, values);
    var padValue = (high - low) * 0.08 || Math.abs(high) * 0.08 || 1;
    var min = low - padValue;
    var max = high + padValue;
    if (low >= 0 && min < 0) min = 0;
    var t0 = stamp(points[0][0]);
    var t1 = stamp(points[points.length - 1][0]);
    if (t1 === t0) t1 += 1;

    function x(iso) {
      return pad.left + ((stamp(iso) - t0) / (t1 - t0)) * plotWidth;
    }
    function y(value) {
      return pad.top + (1 - (value - min) / (max - min)) * plotHeight;
    }

    while (svg.firstChild) svg.removeChild(svg.firstChild);
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);

    var grid = document.createElementNS("http://www.w3.org/2000/svg", "g");
    niceTicks(min, max).forEach(function (tick) {
      var line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      var yy = y(tick);
      line.setAttribute("x1", pad.left);
      line.setAttribute("x2", width - pad.right);
      line.setAttribute("y1", yy);
      line.setAttribute("y2", yy);
      line.setAttribute("stroke", "rgba(28,28,26,0.12)");
      grid.appendChild(line);
      var label = document.createElementNS("http://www.w3.org/2000/svg", "text");
      label.setAttribute("x", pad.left - 8);
      label.setAttribute("y", yy + 4);
      label.setAttribute("text-anchor", "end");
      label.setAttribute("fill", "#1c1c1a");
      label.setAttribute("font-size", "12");
      label.setAttribute("font-family", "Helvetica, Arial, sans-serif");
      var whole = Math.abs(tick - Math.round(tick)) < 1e-6;
      var decimals = Math.abs(tick) >= 100 || series.decimals === 0 || whole ? 0 : series.decimals;
      if (Math.abs(tick) < Math.pow(10, -decimals) / 2) tick = 0;
      label.textContent = formatValue(tick, decimals);
      grid.appendChild(label);
    });
    yearLabels(points, x).forEach(function (item) {
      var label = document.createElementNS("http://www.w3.org/2000/svg", "text");
      label.setAttribute("x", item.xx);
      label.setAttribute("y", height - 8);
      label.setAttribute("text-anchor", item.xx < pad.left + 24 ? "start" : item.xx > width - pad.right - 24 ? "end" : "middle");
      label.setAttribute("fill", "#1c1c1a");
      label.setAttribute("font-size", "12");
      label.setAttribute("font-family", "Helvetica, Arial, sans-serif");
      label.textContent = String(item.year);
      grid.appendChild(label);
    });
    svg.appendChild(grid);

    var path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "#1c1c1a");
    path.setAttribute("stroke-width", "1.7");
    path.setAttribute("stroke-linejoin", "round");
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("d", points.map(function (point, index) {
      return (index ? "L" : "M") + x(point[0]).toFixed(2) + " " + y(point[1]).toFixed(2);
    }).join(" "));
    svg.appendChild(path);

    var dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    dot.setAttribute("r", "3.5");
    dot.setAttribute("fill", "#1c1c1a");
    dot.setAttribute("cx", x(points[points.length - 1][0]));
    dot.setAttribute("cy", y(points[points.length - 1][1]));
    svg.appendChild(dot);

    var hit = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    hit.setAttribute("x", pad.left);
    hit.setAttribute("y", pad.top);
    hit.setAttribute("width", plotWidth);
    hit.setAttribute("height", plotHeight);
    hit.setAttribute("fill", "transparent");
    svg.appendChild(hit);

    svg._econ = { points: points, x: x, y: y, pad: pad };
  }

  function nearest(svg, clientX) {
    var info = svg._econ;
    var rect = svg.getBoundingClientRect();
    var local = ((clientX - rect.left) / rect.width) * 720;
    var best = info.points[0];
    var bestDist = Infinity;
    info.points.forEach(function (point) {
      var dist = Math.abs(info.x(point[0]) - local);
      if (dist < bestDist) {
        best = point;
        bestDist = dist;
      }
    });
    return best;
  }

  function setReadout(card, series, point) {
    var fiscal = series.frequency === "Fiscal year";
    card.querySelector(".chart-readout").textContent =
      formatValue(point[1], series.decimals) + " · " + formatWhen(point[0], fiscal);
  }

  function renderSeries(card, series) {
    var points = visiblePoints(series);
    var svg = card.querySelector("svg");
    draw(svg, series, points);
    setReadout(card, series, points[points.length - 1]);
    var fullStart = series.points[0][0];
    var note = card.querySelector(".chart-note");
    var startsLater = points[0][0] === fullStart && state.range !== "all";
    note.hidden = !startsLater;
    if (startsLater) {
      note.textContent = "This series starts in " + formatWhen(fullStart, series.frequency === "Fiscal year") + ".";
    }
  }

  function renderAll() {
    document.querySelectorAll(".chart-card").forEach(function (card) {
      renderSeries(card, card._series);
    });
  }

  function showTab(id) {
    state.tab = id;
    tabsEl.querySelectorAll("button").forEach(function (button) {
      var selected = button.dataset.tab === id;
      button.setAttribute("aria-selected", selected ? "true" : "false");
      button.tabIndex = selected ? 0 : -1;
    });
    panelsEl.querySelectorAll(".econ-panel").forEach(function (panel) {
      panel.hidden = panel.dataset.tab !== id;
    });
    if (history.replaceState) history.replaceState(null, "", "#" + id);
  }

  function buildControls() {
    TABS.forEach(function (tab) {
      var button = document.createElement("button");
      button.type = "button";
      button.dataset.tab = tab.id;
      button.textContent = tab.label;
      button.setAttribute("role", "tab");
      button.setAttribute("aria-selected", "false");
      button.addEventListener("click", function () { showTab(tab.id); });
      tabsEl.appendChild(button);
    });
    var label = document.createElement("span");
    label.textContent = "Years";
    rangesEl.appendChild(label);
    RANGES.forEach(function (range) {
      var button = document.createElement("button");
      button.type = "button";
      button.textContent = range.label;
      button.setAttribute("aria-pressed", range.id === state.range ? "true" : "false");
      button.addEventListener("click", function () {
        state.range = range.id;
        rangesEl.querySelectorAll("button").forEach(function (other) {
          other.setAttribute("aria-pressed", other === button ? "true" : "false");
        });
        renderAll();
      });
      rangesEl.appendChild(button);
    });
  }

  function link(parent, href, text) {
    if (!/^https?:\/\//.test(href)) return;
    var anchor = document.createElement("a");
    anchor.href = href;
    anchor.textContent = text;
    parent.appendChild(anchor);
  }

  function buildCards(seriesList) {
    var panels = {};
    TABS.forEach(function (tab) {
      var panel = document.createElement("div");
      panel.className = "econ-panel";
      panel.dataset.tab = tab.id;
      panel.setAttribute("role", "tabpanel");
      panel.hidden = true;
      panels[tab.id] = panel;
      panelsEl.appendChild(panel);
    });
    seriesList.forEach(function (series) {
      var card = document.createElement("figure");
      card.className = "chart-card";
      card._series = series;
      var title = document.createElement("h2");
      title.textContent = series.title;
      var readout = document.createElement("p");
      readout.className = "chart-readout";
      var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", series.title);
      var caption = document.createElement("figcaption");
      var meta = document.createElement("p");
      meta.className = "chart-meta";
      meta.textContent = series.frequency + ", " + series.adjustment + ". " + series.unit + ".";
      var note = document.createElement("p");
      note.className = "chart-meta";
      note.textContent = series.note;
      var startNote = document.createElement("p");
      startNote.className = "chart-meta chart-note";
      startNote.hidden = true;
      var source = document.createElement("p");
      source.className = "chart-meta";
      source.appendChild(document.createTextNode("Source: "));
      link(source, series.sourceUrl, series.source);
      caption.appendChild(meta);
      caption.appendChild(note);
      caption.appendChild(startNote);
      caption.appendChild(source);
      card.appendChild(title);
      card.appendChild(readout);
      card.appendChild(svg);
      card.appendChild(caption);
      panels[series.tab].appendChild(card);

      svg.addEventListener("pointermove", function (event) {
        var point = nearest(svg, event.clientX);
        setReadout(card, series, point);
        var dot = svg.querySelector("circle");
        if (dot && svg._econ) {
          dot.setAttribute("cx", svg._econ.x(point[0]));
          dot.setAttribute("cy", svg._econ.y(point[1]));
        }
      });
      svg.addEventListener("pointerleave", function () {
        var points = svg._econ.points;
        var last = points[points.length - 1];
        setReadout(card, series, last);
        var dot = svg.querySelector("circle");
        dot.setAttribute("cx", svg._econ.x(last[0]));
        dot.setAttribute("cy", svg._econ.y(last[1]));
      });
    });
  }

  function measureHeader() {
    var header = document.querySelector(".site-header");
    if (header) document.documentElement.style.setProperty("--header-h", header.offsetHeight + "px");
  }

  function boot(payload) {
    state.data = payload;
    leadEl.textContent =
      "Public price, job, income, and debt series, downloaded " +
      formatUpdated(payload.updated) +
      ". Choose a topic and how many years to show. All keeps the full history of each series, so a short series does not shorten the others.";
    buildControls();
    buildCards(payload.series);
    controlsEl.hidden = false;
    statusEl.hidden = true;
    measureHeader();
    window.addEventListener("resize", measureHeader);
    var hash = location.hash.replace("#", "");
    showTab(TABS.some(function (tab) { return tab.id === hash; }) ? hash : "prices");
    renderAll();
  }

  fetch("data/series.json")
    .then(function (response) {
      if (!response.ok) throw new Error(String(response.status));
      return response.json();
    })
    .then(boot)
    .catch(function () {
      statusEl.textContent = "The saved series did not load.";
    });
})();
