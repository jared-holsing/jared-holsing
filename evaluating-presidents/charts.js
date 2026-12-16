(function () {
  var TABS = [
    { id: "prices", label: "Prices" },
    { id: "jobs", label: "Jobs" },
    { id: "pay", label: "Pay and output" },
    { id: "markets", label: "Markets and debt" },
    { id: "abortion", label: "Abortion" },
    { id: "healthcare", label: "Healthcare" },
    { id: "crime", label: "Crime" },
    { id: "immigration", label: "Immigration" }
  ];
  var AXIS_START = "1950-01-01";
  var ADMINISTRATIONS = [
    { party: "D", start: "1945-04-12", end: "1953-01-20" },
    { party: "R", start: "1953-01-20", end: "1961-01-20" },
    { party: "D", start: "1961-01-20", end: "1963-11-22" },
    { party: "D", start: "1963-11-22", end: "1969-01-20" },
    { party: "R", start: "1969-01-20", end: "1974-08-09" },
    { party: "R", start: "1974-08-09", end: "1977-01-20" },
    { party: "D", start: "1977-01-20", end: "1981-01-20" },
    { party: "R", start: "1981-01-20", end: "1989-01-20" },
    { party: "R", start: "1989-01-20", end: "1993-01-20" },
    { party: "D", start: "1993-01-20", end: "2001-01-20" },
    { party: "R", start: "2001-01-20", end: "2009-01-20" },
    { party: "D", start: "2009-01-20", end: "2017-01-20" },
    { party: "R", start: "2017-01-20", end: "2021-01-20" },
    { party: "D", start: "2021-01-20", end: "2025-01-20" },
    { party: "R", start: "2025-01-20", end: "2099-01-20" }
  ];
  var PARTY_FILL = { D: "#d5e3f5", R: "#f3cfcf" };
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

  function formatWhen(iso, series) {
    var parts = iso.split("-");
    if (series.frequency === "Fiscal year") return "FY " + parts[0];
    if (series.frequency === "Annual") return parts[0];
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

  function axisWindow() {
    var present = AXIS_START;
    state.data.series.forEach(function (series) {
      var end = series.points[series.points.length - 1][0];
      if (series.preliminary) {
        series.preliminary.points.forEach(function (point) {
          if (point[0] > end) end = point[0];
        });
      }
      if (end > present) present = end;
    });
    var chosen = RANGES.filter(function (item) { return item.id === state.range; })[0];
    var start = AXIS_START;
    if (chosen.years) {
      var zoomed = new Date(stamp(present) - chosen.years * 365.25 * 24 * 60 * 60 * 1000);
      var iso = zoomed.toISOString().slice(0, 10);
      if (iso > start) start = iso;
    }
    return { start: start, end: present };
  }

  function pointsInWindow(series, bounds) {
    return series.points.filter(function (point) {
      return point[0] >= bounds.start && point[0] <= bounds.end;
    });
  }

  function preliminaryInWindow(series, bounds) {
    if (!series.preliminary) return [];
    return series.preliminary.points.filter(function (point) {
      return point[0] >= bounds.start && point[0] <= bounds.end;
    }).map(function (point) {
      var marked = point.slice();
      marked.preliminary = true;
      return marked;
    });
  }

  function preliminarySpan(point) {
    var numbers = [];
    var label = null;
    for (var index = 2; index < point.length; index++) {
      if (typeof point[index] === "number") numbers.push(point[index]);
      else if (typeof point[index] === "string") label = point[index];
    }
    return {
      low: numbers.length >= 2 ? numbers[0] : null,
      high: numbers.length >= 2 ? numbers[1] : null,
      label: label
    };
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

  function yearLabels(startIso, endIso, xOf) {
    var first = stamp(startIso);
    var last = stamp(endIso);
    var y0 = Number(startIso.slice(0, 4));
    var y1 = Number(endIso.slice(0, 4));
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
    var startX = xOf(startIso);
    if (!candidates.length || candidates[0].xx - startX >= minGap) {
      candidates.unshift({ year: y0, xx: startX });
    }
    if (!candidates.length || candidates[candidates.length - 1].year !== y1) {
      candidates.push({ year: y1, xx: xOf(endIso) });
    }
    var kept = [];
    for (var i = candidates.length - 1; i >= 0; i--) {
      if (!kept.length || kept[0].xx - candidates[i].xx >= minGap) kept.unshift(candidates[i]);
    }
    return kept;
  }

  function draw(svg, series, points, bounds) {
    var width = 720;
    var height = 300;
    var pad = { left: 62, right: 14, top: 12, bottom: 30 };
    var plotWidth = width - pad.left - pad.right;
    var plotHeight = height - pad.top - pad.bottom;
    var t0 = stamp(bounds.start);
    var t1 = stamp(bounds.end);
    if (t1 <= t0) t1 = t0 + 1;
    var hasPoints = points.length > 0;
    var prelim = preliminaryInWindow(series, bounds);
    var values = hasPoints ? points.map(function (point) { return point[1]; }) : [];
    prelim.forEach(function (point) {
      values.push(point[1]);
      var span = preliminarySpan(point);
      if (span.low !== null) values.push(span.low, span.high);
    });
    if (!values.length) values = [0, 1];
    var low = Math.min.apply(null, values);
    var high = Math.max.apply(null, values);
    var min = Math.min(0, low);
    var max = Math.max(0, high);
    var padValue = (max - min) * 0.06 || 1;
    if (low < 0) min = low - padValue;
    if (high > 0) max = high + padValue;
    if (max === min) max = min + 1;

    function x(iso) {
      return pad.left + ((stamp(iso) - t0) / (t1 - t0)) * plotWidth;
    }
    function y(value) {
      return pad.top + (1 - (value - min) / (max - min)) * plotHeight;
    }

    while (svg.firstChild) svg.removeChild(svg.firstChild);
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);

    var bands = document.createElementNS("http://www.w3.org/2000/svg", "g");
    ADMINISTRATIONS.forEach(function (admin) {
      if (admin.end <= bounds.start || admin.start >= bounds.end) return;
      var from = admin.start < bounds.start ? bounds.start : admin.start;
      var to = admin.end > bounds.end ? bounds.end : admin.end;
      var x0 = x(from);
      var x1 = x(to);
      if (x1 - x0 < 0.5) return;
      var band = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      band.setAttribute("x", x0.toFixed(2));
      band.setAttribute("y", pad.top);
      band.setAttribute("width", (x1 - x0).toFixed(2));
      band.setAttribute("height", plotHeight);
      band.setAttribute("fill", PARTY_FILL[admin.party]);
      bands.appendChild(band);
      if (admin.start > bounds.start && admin.start < bounds.end) {
        var seam = document.createElementNS("http://www.w3.org/2000/svg", "line");
        var seamX = x(admin.start);
        seam.setAttribute("x1", seamX.toFixed(2));
        seam.setAttribute("x2", seamX.toFixed(2));
        seam.setAttribute("y1", pad.top);
        seam.setAttribute("y2", pad.top + plotHeight);
        seam.setAttribute("stroke", "rgba(28,28,26,0.28)");
        seam.setAttribute("stroke-width", "1");
        bands.appendChild(seam);
      }
    });
    svg.appendChild(bands);

    var grid = document.createElementNS("http://www.w3.org/2000/svg", "g");
    if (hasPoints) niceTicks(min, max).forEach(function (tick) {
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
    yearLabels(bounds.start, bounds.end, x).forEach(function (item) {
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

    if (hasPoints) {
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
    }

    if (prelim.length) {
      var anchor = null;
      points.forEach(function (point) {
        if (point[0] <= prelim[0][0]) anchor = point;
      });
      var chain = anchor ? [anchor].concat(prelim) : prelim;
      var estimate = document.createElementNS("http://www.w3.org/2000/svg", "path");
      estimate.setAttribute("fill", "none");
      estimate.setAttribute("stroke", "#1c1c1a");
      estimate.setAttribute("stroke-width", "1.5");
      estimate.setAttribute("stroke-dasharray", "5 4");
      estimate.setAttribute("d", chain.map(function (point, index) {
        return (index ? "L" : "M") + x(point[0]).toFixed(2) + " " + y(point[1]).toFixed(2);
      }).join(" "));
      svg.appendChild(estimate);
      prelim.forEach(function (point) {
        var cx = x(point[0]);
        var cy = y(point[1]);
        var span = preliminarySpan(point);
        if (span.low !== null) {
          var whisker = document.createElementNS("http://www.w3.org/2000/svg", "line");
          whisker.setAttribute("x1", cx.toFixed(2));
          whisker.setAttribute("x2", cx.toFixed(2));
          whisker.setAttribute("y1", y(span.low).toFixed(2));
          whisker.setAttribute("y2", y(span.high).toFixed(2));
          whisker.setAttribute("stroke", "#1c1c1a");
          whisker.setAttribute("stroke-width", "1.4");
          svg.appendChild(whisker);
          [span.low, span.high].forEach(function (end) {
            var cap = document.createElementNS("http://www.w3.org/2000/svg", "line");
            cap.setAttribute("x1", (cx - 5).toFixed(2));
            cap.setAttribute("x2", (cx + 5).toFixed(2));
            cap.setAttribute("y1", y(end).toFixed(2));
            cap.setAttribute("y2", y(end).toFixed(2));
            cap.setAttribute("stroke", "#1c1c1a");
            cap.setAttribute("stroke-width", "1.4");
            svg.appendChild(cap);
          });
        }
        var size = 6;
        var mark = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
        mark.setAttribute("points", [
          [cx, cy - size],
          [cx + size, cy],
          [cx, cy + size],
          [cx - size, cy]
        ].map(function (pair) { return pair[0].toFixed(2) + "," + pair[1].toFixed(2); }).join(" "));
        mark.setAttribute("fill", "#fffdf8");
        mark.setAttribute("stroke", "#1c1c1a");
        mark.setAttribute("stroke-width", "1.6");
        svg.appendChild(mark);
      });
    }

    if (!hasPoints && !prelim.length) {
      var message = document.createElementNS("http://www.w3.org/2000/svg", "text");
      message.setAttribute("x", pad.left + plotWidth / 2);
      message.setAttribute("y", pad.top + plotHeight / 2);
      message.setAttribute("text-anchor", "middle");
      message.setAttribute("fill", "#1c1c1a");
      message.setAttribute("font-size", "14");
      message.setAttribute("font-family", "Helvetica, Arial, sans-serif");
      message.textContent = "No observations in these years.";
      svg.appendChild(message);
    }

    var hit = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    hit.setAttribute("x", pad.left);
    hit.setAttribute("y", pad.top);
    hit.setAttribute("width", plotWidth);
    hit.setAttribute("height", plotHeight);
    hit.setAttribute("fill", "transparent");
    svg.appendChild(hit);

    svg._econ = { points: points, preliminary: prelim, x: x, y: y, pad: pad };
  }

  function nearest(svg, clientX) {
    var info = svg._econ;
    var rect = svg.getBoundingClientRect();
    var local = ((clientX - rect.left) / rect.width) * 720;
    var candidates = info.points.concat(info.preliminary || []);
    if (!candidates.length) return null;
    var best = candidates[0];
    var bestDist = Infinity;
    candidates.forEach(function (point) {
      var dist = Math.abs(info.x(point[0]) - local);
      if (dist < bestDist) {
        best = point;
        bestDist = dist;
      }
    });
    return best;
  }

  function setReadout(card, series, point) {
    var when = preliminarySpan(point).label || formatWhen(point[0], series);
    var text = formatValue(point[1], series.decimals) + " · " + when;
    if (point.preliminary) text += " · preliminary";
    card.querySelector(".chart-readout").textContent = text;
  }

  function renderSeries(card, series) {
    var bounds = axisWindow();
    var points = pointsInWindow(series, bounds);
    var svg = card.querySelector("svg");
    draw(svg, series, points, bounds);
    if (points.length) setReadout(card, series, points[points.length - 1]);
    else card.querySelector(".chart-readout").textContent = "No observations in these years.";
    var notes = [];
    var firstYear = Number(series.points[0][0].slice(0, 4));
    if (firstYear > Number(bounds.start.slice(0, 4))) {
      notes.push("The line starts in " + formatWhen(series.points[0][0], series) + ". The axis still begins in " + bounds.start.slice(0, 4) + ".");
    }
    var last = series.points[series.points.length - 1][0];
    var extendsLater = series.preliminary && series.preliminary.points.some(function (point) {
      return point[0] > last;
    });
    if (!extendsLater && stamp(bounds.end) - stamp(last) > 500 * 24 * 60 * 60 * 1000) {
      notes.push("The latest point is " + formatWhen(last, series) + ".");
    }
    var note = card.querySelector(".chart-note");
    note.hidden = !notes.length;
    note.textContent = notes.join(" ");
  }

  function renderAll() {
    document.querySelectorAll(".chart-card").forEach(function (card) {
      renderSeries(card, card._series);
    });
  }

  function showTab(id) {
    var switching = state.tab !== id;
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
    if (switching) window.scrollTo(0, 0);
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

  function preliminaryHasRange(series) {
    return series.preliminary.points.some(function (point) {
      var count = 0;
      for (var index = 2; index < point.length; index++) {
        if (typeof point[index] === "number") count += 1;
      }
      return count >= 2;
    });
  }

  function noteMark(withRange) {
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", withRange ? "note-mark range" : "note-mark");
    svg.setAttribute("aria-hidden", "true");
    function add(name, attrs) {
      var element = document.createElementNS("http://www.w3.org/2000/svg", name);
      Object.keys(attrs).forEach(function (key) { element.setAttribute(key, attrs[key]); });
      svg.appendChild(element);
    }
    if (withRange) {
      svg.setAttribute("viewBox", "0 0 14 18");
      svg.setAttribute("width", "13");
      svg.setAttribute("height", "16");
      add("line", { x1: "7", x2: "7", y1: "1.2", y2: "16.8", stroke: "#1c1c1a", "stroke-width": "1.3" });
      add("line", { x1: "3.4", x2: "10.6", y1: "1.2", y2: "1.2", stroke: "#1c1c1a", "stroke-width": "1.3" });
      add("line", { x1: "3.4", x2: "10.6", y1: "16.8", y2: "16.8", stroke: "#1c1c1a", "stroke-width": "1.3" });
      add("polygon", {
        points: "7,4.4 11,9 7,13.6 3,9",
        fill: "#fffdf8",
        stroke: "#1c1c1a",
        "stroke-width": "1.3"
      });
    } else {
      svg.setAttribute("viewBox", "0 0 12 12");
      svg.setAttribute("width", "11");
      svg.setAttribute("height", "11");
      add("polygon", {
        points: "6,0.7 11.3,6 6,11.3 0.7,6",
        fill: "#fffdf8",
        stroke: "#1c1c1a",
        "stroke-width": "1.3"
      });
    }
    return svg;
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
      if (series.preliminary) {
        var prelimNote = document.createElement("p");
        prelimNote.className = "chart-meta";
        prelimNote.appendChild(noteMark(preliminaryHasRange(series)));
        prelimNote.appendChild(document.createTextNode(" " + series.preliminary.note + " "));
        link(prelimNote, series.preliminary.sourceUrl, series.preliminary.source);
        caption.appendChild(prelimNote);
      }
      card.appendChild(title);
      card.appendChild(readout);
      card.appendChild(svg);
      card.appendChild(caption);
      panels[series.tab].appendChild(card);

      svg.addEventListener("pointermove", function (event) {
        var point = nearest(svg, event.clientX);
        if (!point) return;
        setReadout(card, series, point);
        var dot = svg.querySelector("circle");
        if (dot && svg._econ && !point.preliminary) {
          dot.setAttribute("cx", svg._econ.x(point[0]));
          dot.setAttribute("cy", svg._econ.y(point[1]));
        }
      });
      svg.addEventListener("pointerleave", function () {
        var points = svg._econ.points;
        if (!points.length) return;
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
      "Public series, downloaded " +
      formatUpdated(payload.updated) +
      ". Every chart uses the same years. All runs from 1950 to the latest month in this file, and a series that starts later leaves the earlier years blank. The year buttons zoom in from that same present.";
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

  fetch("data/series.json?v=10")
    .then(function (response) {
      if (!response.ok) throw new Error(String(response.status));
      return response.json();
    })
    .then(boot)
    .catch(function () {
      statusEl.textContent = "The saved series did not load.";
    });
})();
