(function () {
  var DATA_URL = "/ncaa_tournament/data/latest.json";
  var WORKER_URL = window.TRACKER_WORKER_URL || "";
  var basePixelRatio = window.devicePixelRatio || 1;
  var state = {
    data: null,
    teamsById: {},
    conferencesById: {},
    selected: null,
    matches: [],
    activeIndex: -1,
    dots: [],
    holdTimer: null,
    holding: false,
    holdStart: null,
    tooltipTeam: null,
    keyboardConf: 0,
    keyboardTeam: 0,
    refreshChecked: false,
    cardCollapsed: false
  };

  var els = {
    search: document.getElementById("team-search"),
    list: document.getElementById("team-list"),
    clear: document.getElementById("clear-search"),
    empty: document.getElementById("search-empty"),
    card: document.getElementById("team-card"),
    cardToggle: document.getElementById("card-toggle"),
    cardDetails: document.getElementById("card-details"),
    answer: document.getElementById("card-answer"),
    status: document.getElementById("card-status"),
    grid: document.getElementById("card-grid"),
    live: document.getElementById("live-region"),
    meta: document.getElementById("meta-line"),
    loadError: document.getElementById("load-error"),
    retry: document.getElementById("retry-load"),
    fixture: document.getElementById("fixture-note"),
    season: document.getElementById("season-note"),
    early: document.getElementById("early-note"),
    actual: document.getElementById("actual-note"),
    legendClinched: document.getElementById("legend-clinched"),
    plot: document.getElementById("chart-plot"),
    scroll: document.getElementById("chart-scroll"),
    axis: document.getElementById("chart-axis"),
    hint: document.getElementById("chart-hint"),
    cutoffLine: document.getElementById("cutoff-line"),
    tooltip: document.getElementById("tooltip"),
    tooltipText: document.getElementById("tooltip-text"),
    tooltipSelect: document.getElementById("tooltip-select"),
    field: document.getElementById("field-list"),
    lastFour: document.getElementById("last-four"),
    firstFour: document.getElementById("first-four"),
    refresh: document.getElementById("refresh-line")
  };

  function normalize(value) {
    return String(value || "")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/&/g, " and ")
      .replace(/['’]/g, "")
      .replace(/[^a-z0-9]+/g, " ")
      .trim();
  }

  function conferenceOf(team) {
    return state.conferencesById[team.conferenceId] || { name: "Not available", shortName: "" };
  }

  function statusWords(team) {
    if (team.ineligible) return "Not eligible for the tournament";
    if (state.data && state.data.isActualField) {
      if (team.status === "clinched" || team.status === "leader") return "Automatic bid";
      if (team.status === "atLarge") return "At-large team";
      return "Not in the field";
    }
    if (team.status === "clinched") return "Automatic bid clinched";
    if (team.status === "leader") return "Projected conference champion";
    if (team.status === "atLarge") return "Projected at-large team";
    return "Not in the projected field";
  }

  function spotsText(team) {
    if (team.ineligible || team.status === "clinched" || team.status === "leader") return "";
    var spots = team.spotsFromCutoff;
    if (spots == null) return "";
    var n = Math.abs(spots);
    if (spots > 0) return n + (n === 1 ? " spot above the cutoff" : " spots above the cutoff");
    if (spots < 0) return n + (n === 1 ? " spot below the cutoff" : " spots below the cutoff");
    return "On the cutoff";
  }

  function cardAnswer(team) {
    var conf = conferenceOf(team);
    if (team.ineligible) return "Not eligible for the tournament.";
    if (state.data.isActualField) {
      if (team.status === "out") return "Not in the tournament field.";
      return "In the tournament field.";
    }
    if (team.status === "clinched") return "In. Automatic bid clinched.";
    if (team.status === "leader") {
      if (team.rank > state.data.cutoffRank) {
        return "In as the projected " + conf.name + " champion. On rank alone it would be out.";
      }
      return "In as the projected " + conf.name + " champion.";
    }
    if (team.status === "atLarge") {
      var above = Math.max(team.spotsFromCutoff || 0, 0);
      if (above === 0) return "In, on the cutoff. Projected at-large team.";
      return "In, by " + above + (above === 1 ? " spot." : " spots.") + " Projected at-large team.";
    }
    var below = Math.abs(team.spotsFromCutoff || 0);
    return "Out, by " + below + (below === 1 ? " spot." : " spots.") + " Would need to climb or win its conference.";
  }

  function rankChangeText(team) {
    if (team.rankChange == null) return "Not available";
    if (team.rankChange > 0) return "Up " + team.rankChange;
    if (team.rankChange < 0) return "Down " + Math.abs(team.rankChange);
    return "No change";
  }

  function gameText(game, upcoming) {
    if (!game) return "Not available";
    var site = game.site === "home" ? "vs" : game.site === "away" ? "at" : "vs";
    if (game.site === "neutral") site = "vs";
    var line = game.date + " " + site + " " + (game.opponent || "Not available");
    if (!upcoming && game.result) line += ", " + game.result;
    if (game.site === "neutral") line += " (neutral)";
    return line;
  }

  function formatEastern(iso) {
    if (!iso) return "Not available";
    var date = new Date(iso);
    if (isNaN(date.getTime())) return "Not available";
    return new Intl.DateTimeFormat("en-US", {
      timeZone: "America/New_York",
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit"
    }).format(date) + " Eastern";
  }

  function formatDay(value) {
    if (!value) return "Not available";
    var parts = value.split("-");
    if (parts.length !== 3) return value;
    var date = new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])));
    return new Intl.DateTimeFormat("en-US", {
      timeZone: "UTC",
      month: "short",
      day: "numeric",
      year: "numeric"
    }).format(date);
  }

  function setText(node, value) {
    node.textContent = value;
  }

  function clearNode(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function addDef(label, value) {
    var dt = document.createElement("dt");
    var dd = document.createElement("dd");
    setText(dt, label);
    setText(dd, value);
    els.grid.appendChild(dt);
    els.grid.appendChild(dd);
  }

  var SEARCH_ALIASES = {
    uconn: ["connecticut"],
    connecticut: ["uconn"],
    "ole miss": ["mississippi"],
    mississippi: ["ole miss"],
    "nc state": ["north carolina state"],
    "st johns": ["saint johns", "st johns"],
    "saint marys": ["st marys"]
  };

  function labelsFor(team) {
    var labels = [team.name].concat(team.aliases || []);
    var extra = SEARCH_ALIASES[normalize(team.name)] || [];
    return labels.concat(extra);
  }

  function matchScore(team, query) {
    var best = 99;
    labelsFor(team).forEach(function (label) {
      var text = normalize(label);
      if (!text) return;
      if (text === query) best = Math.min(best, 0);
      else if (text.indexOf(query) === 0) best = Math.min(best, 1);
      else if (text.split(" ").some(function (word) { return word.indexOf(query) === 0; })) best = Math.min(best, 2);
      else if (text.indexOf(query) !== -1) best = Math.min(best, 3);
    });
    return best;
  }

  function searchTeams(raw) {
    var query = normalize(raw);
    if (!query || !state.data) return [];
    return state.data.teams
      .map(function (team) { return { team: team, score: matchScore(team, query) }; })
      .filter(function (row) { return row.score < 99; })
      .sort(function (a, b) {
        if (a.score !== b.score) return a.score - b.score;
        return a.team.name.localeCompare(b.team.name);
      })
      .slice(0, 8)
      .map(function (row) { return row.team; });
  }

  function renderMatches() {
    clearNode(els.list);
    state.matches.forEach(function (team, index) {
      var item = document.createElement("li");
      item.setAttribute("role", "option");
      item.id = "team-option-" + index;
      item.setAttribute("aria-selected", index === state.activeIndex ? "true" : "false");
      var name = document.createElement("div");
      setText(name, team.name);
      var conf = document.createElement("div");
      conf.className = "conf";
      setText(conf, conferenceOf(team).name);
      item.appendChild(name);
      item.appendChild(conf);
      item.addEventListener("mousedown", function (event) {
        event.preventDefault();
        selectTeam(team, true);
      });
      els.list.appendChild(item);
    });
    var open = state.matches.length > 0;
    els.list.hidden = !open;
    els.search.setAttribute("aria-expanded", open ? "true" : "false");
    if (state.activeIndex >= 0) els.search.setAttribute("aria-activedescendant", "team-option-" + state.activeIndex);
    else els.search.removeAttribute("aria-activedescendant");
  }

  function updateSearchUi() {
    var value = els.search.value.trim();
    els.clear.hidden = !value;
    if (!value) {
      state.matches = [];
      state.activeIndex = -1;
      els.empty.hidden = true;
      renderMatches();
      return;
    }
    state.matches = searchTeams(value);
    state.activeIndex = state.matches.length ? 0 : -1;
    els.empty.hidden = state.matches.length > 0;
    renderMatches();
  }

  function applyCardCollapse() {
    els.cardDetails.hidden = state.cardCollapsed;
    els.cardToggle.setAttribute("aria-expanded", state.cardCollapsed ? "false" : "true");
    setText(els.cardToggle, state.cardCollapsed ? "Show details" : "Hide details");
  }

  function renderCard(team) {
    els.card.hidden = false;
    applyCardCollapse();
    setText(els.answer, cardAnswer(team));
    setText(els.status, statusWords(team) + (spotsText(team) ? ". " + spotsText(team) + "." : ""));
    clearNode(els.grid);
    addDef("Résumé rank", "No. " + team.rank);
    addDef("Weekly change", rankChangeText(team));
    if (team.ineligible) addDef("Eligibility", "Not eligible for the tournament");
    els.status.hidden = true;
    addDef("Record", team.record || "Not available");
    addDef("Conference", conferenceOf(team).name);
    addDef("Conference record", (team.conferenceRecord || "Not available") + (team.conferenceRank ? ", " + team.conferenceRank + placeSuffix(team.conferenceRank) + " in conference" : ""));
    addDef("Last five", team.lastFive || "Not available");
    addDef("Last game", gameText(team.lastGame, false));
    addDef("Next game", gameText(team.nextGame, true));
    setText(els.live, team.name + ". " + cardAnswer(team));
  }

  function placeSuffix(n) {
    var mod = n % 100;
    if (mod >= 11 && mod <= 13) return "th";
    if (n % 10 === 1) return "st";
    if (n % 10 === 2) return "nd";
    if (n % 10 === 3) return "rd";
    return "th";
  }

  function selectTeam(team, fromSearch) {
    state.selected = team;
    els.search.value = team.name;
    els.clear.hidden = false;
    state.matches = [];
    renderMatches();
    els.empty.hidden = true;
    renderCard(team);
    drawChart();
    scrollToTeam(team);
    var url = new URL(window.location.href);
    url.searchParams.set("team", team.slug);
    history.replaceState({}, "", url);
    if (fromSearch) maybeRefresh();
  }

  function restoreFromUrl() {
    var slug = new URL(window.location.href).searchParams.get("team");
    if (!slug || !state.data) return;
    var team = state.data.teams.find(function (item) { return item.slug === slug; });
    if (team) selectTeam(team, true);
  }

  function dataIsStale(data) {
    var generated = Date.parse(data.generatedAt);
    if (isNaN(generated)) return false;
    return Date.now() - generated >= 24 * 60 * 60 * 1000;
  }

  function hideRefreshLine() {
    els.refresh.hidden = true;
    setText(els.refresh, "");
  }

  function showRefreshLine(text) {
    setText(els.refresh, text);
    els.refresh.hidden = false;
  }

  function pollForUpdate(originalGeneratedAt, startedAt) {
    if (Date.now() - startedAt > 5 * 60 * 1000) {
      hideRefreshLine();
      return;
    }
    fetch(DATA_URL + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (response) {
        if (!response.ok) throw new Error("bad status");
        return response.json();
      })
      .then(function (data) {
        if (data.generatedAt && data.generatedAt !== originalGeneratedAt) {
          applyData(data, { keepSelection: true });
          showRefreshLine("Updated just now");
          return;
        }
        setTimeout(function () { pollForUpdate(originalGeneratedAt, startedAt); }, 20000);
      })
      .catch(function () {
        setTimeout(function () { pollForUpdate(originalGeneratedAt, startedAt); }, 20000);
      });
  }

  function maybeRefresh() {
    if (state.refreshChecked || !state.data) return;
    state.refreshChecked = true;
    if (!dataIsStale(state.data) || !WORKER_URL) return;
    var originalGeneratedAt = state.data.generatedAt;
    fetch(WORKER_URL.replace(/\/$/, "") + "/refresh", {
      method: "POST",
      headers: { Accept: "application/json" }
    })
      .then(function (response) {
        if (!response.ok) throw new Error("bad status");
        return response.json();
      })
      .then(function (payload) {
        if (!payload || payload.state !== "started") return;
        showRefreshLine("Checking for newer results. This can take a few minutes.");
        setTimeout(function () {
          pollForUpdate(originalGeneratedAt, Date.now());
        }, 20000);
      })
      .catch(function () {
        hideRefreshLine();
      });
  }

  function chartZoom() {
    var viewScale = window.visualViewport && window.visualViewport.scale ? window.visualViewport.scale : 1;
    var pixelScale = (window.devicePixelRatio || 1) / basePixelRatio;
    return Math.max(1, viewScale, pixelScale);
  }

  function markerScale() {
    return Math.max(0.4, 1 / chartZoom());
  }

  function chartMetrics() {
    var conferences = state.data.conferences;
    var desktop = window.innerWidth >= 1100;
    var col = desktop ? Math.max(34, Math.floor((Math.min(window.innerWidth, 1400) - 80) / conferences.length)) : 34;
    var width = Math.max(conferences.length * col, 320);
    var height = window.innerWidth < 720 ? 620 : 700;
    return { col: col, width: width, height: height, top: 42, bottom: 108, left: 8, right: 8 };
  }

  function yForRank(rank, metrics, teamCount) {
    var inner = metrics.height - metrics.top - metrics.bottom;
    if (teamCount <= 1) return metrics.top;
    return metrics.top + ((rank - 1) / (teamCount - 1)) * inner;
  }

  function drawAxis(metrics, teamCount) {
    clearNode(els.axis);
    els.axis.style.height = metrics.height + "px";
    [1, Math.round(teamCount / 4), Math.round(teamCount / 2), Math.round((teamCount * 3) / 4), teamCount].forEach(function (rank) {
      var label = document.createElement("div");
      label.className = "axis-label";
      setText(label, String(rank));
      label.style.position = "absolute";
      label.style.right = "0.35rem";
      label.style.top = yForRank(rank, metrics, teamCount) - 8 + "px";
      label.style.fontSize = "0.75rem";
      els.axis.appendChild(label);
    });
  }

  function drawChart() {
    if (!state.data) return;
    var metrics = chartMetrics();
    var teamCount = state.data.teams.length;
    drawAxis(metrics, teamCount);
    els.plot.style.width = metrics.width + "px";
    els.plot.style.height = metrics.height + "px";
    clearNode(els.plot);
    state.dots = [];

    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", String(metrics.width));
    svg.setAttribute("height", String(metrics.height));
    svg.setAttribute("aria-hidden", "true");

    var cutoffY = yForRank(state.data.cutoffRank || 1, metrics, teamCount);
    var cutoff = document.createElementNS("http://www.w3.org/2000/svg", "line");
    cutoff.setAttribute("x1", "0");
    cutoff.setAttribute("x2", String(metrics.width));
    cutoff.setAttribute("y1", String(cutoffY));
    cutoff.setAttribute("y2", String(cutoffY));
    cutoff.setAttribute("stroke", "#1c1c1a");
    cutoff.setAttribute("stroke-dasharray", "5 4");
    cutoff.setAttribute("stroke-width", "1");
    svg.appendChild(cutoff);
    setText(els.cutoffLine, "At-large cutoff: No. " + state.data.cutoffRank);

    state.data.conferences.forEach(function (conference, index) {
      var x = index * metrics.col + metrics.col / 2;
      var selectedHere = state.selected && state.selected.conferenceId === conference.id;
      var line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("x1", String(x));
      line.setAttribute("x2", String(x));
      line.setAttribute("y1", String(metrics.top));
      line.setAttribute("y2", String(metrics.height - metrics.bottom));
      line.setAttribute("stroke", selectedHere ? "#1c1c1a" : "rgba(28,28,26,0.28)");
      line.setAttribute("stroke-width", selectedHere ? "1.6" : "1");
      svg.appendChild(line);

      var median = document.createElementNS("http://www.w3.org/2000/svg", "line");
      var my = yForRank(conference.medianRank, metrics, teamCount);
      median.setAttribute("x1", String(x - 8));
      median.setAttribute("x2", String(x + 8));
      median.setAttribute("y1", String(my));
      median.setAttribute("y2", String(my));
      median.setAttribute("stroke", "#8a8680");
      median.setAttribute("stroke-width", "2");
      svg.appendChild(median);

      var count = document.createElementNS("http://www.w3.org/2000/svg", "text");
      count.setAttribute("x", String(x));
      count.setAttribute("y", "16");
      count.setAttribute("text-anchor", "middle");
      count.setAttribute("font-size", "11");
      count.setAttribute("fill", selectedHere ? "#1c1c1a" : "#3a3a36");
      count.textContent = String(conference.teamsIn);
      svg.appendChild(count);

      var name = document.createElementNS("http://www.w3.org/2000/svg", "text");
      name.setAttribute("x", String(x));
      name.setAttribute("y", String(metrics.height - 86));
      name.setAttribute("text-anchor", "end");
      name.setAttribute("font-size", "11");
      name.setAttribute("fill", selectedHere ? "#1c1c1a" : "#3a3a36");
      name.setAttribute("transform", "rotate(-60 " + x + " " + (metrics.height - 86) + ")");
      name.textContent = conference.abbreviation || conference.shortName;
      svg.appendChild(name);
    });

    var order = { out: 0, atLarge: 1, leader: 2, clinched: 3 };
    var drawable = state.data.teams.slice().sort(function (a, b) {
      return (order[a.status] || 0) - (order[b.status] || 0);
    });
    drawable.forEach(function (team) {
      if (state.selected && team.id === state.selected.id) return;
      drawDot(svg, team, metrics, teamCount, false);
    });
    if (state.selected) drawDot(svg, state.selected, metrics, teamCount, true);
    els.plot.appendChild(svg);
  }

  function drawDot(svg, team, metrics, teamCount, searched) {
    var confIndex = state.data.conferences.findIndex(function (conference) { return conference.id === team.conferenceId; });
    if (confIndex < 0) return;
    var x = confIndex * metrics.col + metrics.col / 2;
    var y = yForRank(team.rank, metrics, teamCount);
    var scale = markerScale();
    var group = document.createElementNS("http://www.w3.org/2000/svg", "g");
    var ring = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    ring.setAttribute("cx", String(x));
    ring.setAttribute("cy", String(y));
    ring.setAttribute("r", String((searched ? 11 : 6) * scale));
    ring.setAttribute("fill", "#f3eee4");
    group.appendChild(ring);

    if (team.status === "clinched" && !searched) {
      var diamond = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      var half = 4.5 * scale;
      diamond.setAttribute("x", String(x - half));
      diamond.setAttribute("y", String(y - half));
      diamond.setAttribute("width", String(half * 2));
      diamond.setAttribute("height", String(half * 2));
      diamond.setAttribute("fill", "#0F8F7E");
      diamond.setAttribute("transform", "rotate(45 " + x + " " + y + ")");
      group.appendChild(diamond);
    } else {
      var dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      dot.setAttribute("cx", String(x));
      dot.setAttribute("cy", String(y));
      if (searched) {
        dot.setAttribute("r", String(8 * scale));
        dot.setAttribute("fill", "#FFD400");
        dot.setAttribute("stroke", "#1c1c1a");
        dot.setAttribute("stroke-width", String(3 * scale));
      } else if (team.status === "leader") {
        dot.setAttribute("r", String(5.5 * scale));
        dot.setAttribute("fill", "#D1490C");
      } else if (team.status === "atLarge") {
        dot.setAttribute("r", String(4.5 * scale));
        dot.setAttribute("fill", "#1D4ED8");
      } else {
        dot.setAttribute("r", String(3.4 * scale));
        dot.setAttribute("fill", "#f3eee4");
        dot.setAttribute("stroke", "#6B675E");
        dot.setAttribute("stroke-width", String(1.4 * scale));
      }
      group.appendChild(dot);
    }

    if (searched) {
      var label = document.createElementNS("http://www.w3.org/2000/svg", "text");
      var labelOnLeft = x > metrics.width - 120;
      label.setAttribute("x", String(labelOnLeft ? x - 14 : x + 14));
      label.setAttribute("y", String(y + 4));
      label.setAttribute("text-anchor", labelOnLeft ? "end" : "start");
      label.setAttribute("font-size", "12");
      label.setAttribute("fill", "#1c1c1a");
      label.textContent = team.name;
      group.appendChild(label);
    }
    svg.appendChild(group);
    state.dots.push({ team: team, x: x, y: y });
  }

  function scrollToTeam(team) {
    var metrics = chartMetrics();
    var index = state.data.conferences.findIndex(function (conference) { return conference.id === team.conferenceId; });
    if (index < 0) return;
    var x = index * metrics.col;
    els.scroll.scrollLeft = Math.max(0, x - els.scroll.clientWidth / 2);
  }

  function nearestDot(clientX, clientY, radius) {
    var rect = els.plot.getBoundingClientRect();
    var metrics = chartMetrics();
    var scaleX = rect.width ? metrics.width / rect.width : 1;
    var scaleY = rect.height ? metrics.height / rect.height : 1;
    var x = (clientX - rect.left) * scaleX;
    var y = (clientY - rect.top) * scaleY;
    radius = radius * Math.max(scaleX, scaleY);
    var best = null;
    var bestDist = radius;
    state.dots.forEach(function (dot) {
      var dx = dot.x - x;
      var dy = dot.y - y;
      var dist = Math.sqrt(dx * dx + dy * dy);
      if (dist <= bestDist) {
        bestDist = dist;
        best = dot;
      }
    });
    return best;
  }

  function tooltipCopy(team) {
    return team.name + ". Résumé rank No. " + team.rank + ". " + conferenceOf(team).name + ". " + (team.record || "Not available") + ". " + statusWords(team) + (spotsText(team) ? ". " + spotsText(team) : "") + ".";
  }

  function showTooltip(team, clientX, clientY, withButton) {
    state.tooltipTeam = team;
    setText(els.tooltipText, tooltipCopy(team));
    els.tooltip.hidden = false;
    els.tooltipSelect.hidden = !withButton;
    var pad = 8;
    var width = els.tooltip.offsetWidth;
    var height = els.tooltip.offsetHeight;
    var left = Math.min(Math.max(pad, clientX - width / 2), window.innerWidth - width - pad);
    var top = clientY - height - 16;
    if (top < pad) top = clientY + 18;
    els.tooltip.style.left = left + "px";
    els.tooltip.style.top = top + "px";
  }

  function hideTooltip() {
    els.tooltip.hidden = true;
    els.tooltipSelect.hidden = true;
    state.tooltipTeam = null;
  }

  function renderField() {
    clearNode(els.field);
    clearNode(els.lastFour);
    clearNode(els.firstFour);
    var title = document.querySelector(".field-section h2");
    setText(title, state.data.isActualField ? "The tournament field" : "The projected field");
    state.data.conferences.forEach(function (conference) {
      var members = state.data.teams
        .filter(function (team) { return team.conferenceId === conference.id && (team.status === "clinched" || team.status === "leader" || team.status === "atLarge"); })
        .sort(function (a, b) { return a.rank - b.rank; });
      if (!members.length) return;
      var block = document.createElement("div");
      block.className = "field-conf";
      var heading = document.createElement("h3");
      setText(heading, conference.name);
      var list = document.createElement("ul");
      members.forEach(function (team) {
        var item = document.createElement("li");
        setText(item, team.name + ", No. " + team.rank + ", " + statusWords(team));
        list.appendChild(item);
      });
      block.appendChild(heading);
      block.appendChild(list);
      els.field.appendChild(block);
    });
    var atLarge = state.data.teams.filter(function (team) { return team.status === "atLarge"; }).sort(function (a, b) { return a.rank - b.rank; });
    var out = state.data.teams.filter(function (team) { return team.status === "out" && !team.ineligible; }).sort(function (a, b) { return a.rank - b.rank; });
    atLarge.slice(-4).forEach(function (team) {
      var item = document.createElement("li");
      setText(item, team.name + ", No. " + team.rank);
      els.lastFour.appendChild(item);
    });
    out.slice(0, 4).forEach(function (team) {
      var item = document.createElement("li");
      setText(item, team.name + ", No. " + team.rank);
      els.firstFour.appendChild(item);
    });
  }

  function seasonMessage(data) {
    var now = new Date();
    var eastern = new Date(now.toLocaleString("en-US", { timeZone: "America/New_York" }));
    var month = eastern.getMonth() + 1;
    if (!data.gamesThrough) return month >= 11 || month <= 3 ? "" : "Season starts in November";
    var through = new Date(data.gamesThrough + "T12:00:00");
    var days = (now - through) / 86400000;
    if (days > 30) return month >= 4 && month < 11 ? "Season complete" : "Season starts in November";
    return "";
  }

  function applyData(data, options) {
    state.data = data;
    state.teamsById = {};
    state.conferencesById = {};
    data.teams.forEach(function (team) { state.teamsById[team.id] = team; });
    data.conferences.forEach(function (conference) { state.conferencesById[conference.id] = conference; });
    els.loadError.hidden = true;
    els.fixture.hidden = !data.fixture;
    var season = seasonMessage(data);
    els.season.hidden = !season;
    setText(els.season, season);
    els.early.hidden = !data.earlySeason;
    els.actual.hidden = !data.isActualField;
    els.legendClinched.hidden = !data.teams.some(function (team) { return team.status === "clinched"; });
    setText(els.meta, "Results through " + formatDay(data.gamesThrough) + ". Updated " + formatEastern(data.generatedAt) + ".");
    renderField();
    drawChart();
    if (options && options.keepSelection && state.selected) {
      var updated = state.teamsById[state.selected.id];
      if (updated) {
        state.selected = updated;
        renderCard(updated);
        drawChart();
        scrollToTeam(updated);
        return;
      }
    }
    restoreFromUrl();
  }

  function loadData() {
    els.loadError.hidden = true;
    setText(els.meta, "Loading results…");
    fetch(DATA_URL, { cache: "no-store" })
      .then(function (response) {
        if (!response.ok) throw new Error("bad status");
        return response.json();
      })
      .then(applyData)
      .catch(function () {
        els.loadError.hidden = false;
        setText(els.meta, "Results are not available.");
      });
  }

  els.search.addEventListener("input", updateSearchUi);
  els.search.addEventListener("keydown", function (event) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!state.matches.length) updateSearchUi();
      state.activeIndex = Math.min(state.matches.length - 1, state.activeIndex + 1);
      renderMatches();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      state.activeIndex = Math.max(0, state.activeIndex - 1);
      renderMatches();
    } else if (event.key === "Enter") {
      if (state.activeIndex >= 0 && state.matches[state.activeIndex]) {
        event.preventDefault();
        selectTeam(state.matches[state.activeIndex], true);
      }
    } else if (event.key === "Escape") {
      state.matches = [];
      renderMatches();
    }
  });
  els.clear.addEventListener("click", function () {
    els.search.value = "";
    state.selected = null;
    els.card.hidden = true;
    updateSearchUi();
    drawChart();
    var url = new URL(window.location.href);
    url.searchParams.delete("team");
    history.replaceState({}, "", url);
    els.search.focus();
  });
  els.retry.addEventListener("click", loadData);
  els.cardToggle.addEventListener("click", function () {
    state.cardCollapsed = !state.cardCollapsed;
    applyCardCollapse();
  });
  els.tooltipSelect.addEventListener("click", function () {
    if (state.tooltipTeam) selectTeam(state.tooltipTeam, true);
    hideTooltip();
  });

  els.plot.addEventListener("pointermove", function (event) {
    if (event.pointerType !== "mouse") return;
    var dot = nearestDot(event.clientX, event.clientY, 16);
    if (dot) showTooltip(dot.team, event.clientX, event.clientY, false);
    else hideTooltip();
  });
  els.plot.addEventListener("pointerleave", function (event) {
    if (event.pointerType === "mouse") hideTooltip();
  });
  els.plot.addEventListener("click", function (event) {
    if (event.pointerType && event.pointerType !== "mouse") return;
    var dot = nearestDot(event.clientX, event.clientY, 16);
    if (dot) selectTeam(dot.team, true);
  });

  els.plot.addEventListener("pointerdown", function (event) {
    if (event.pointerType === "mouse") return;
    state.holdStart = { x: event.clientX, y: event.clientY, id: event.pointerId };
    state.holding = false;
    clearTimeout(state.holdTimer);
    state.holdTimer = setTimeout(function () {
      state.holding = true;
      els.hint.hidden = true;
      var dot = nearestDot(event.clientX, event.clientY, 24);
      if (dot) showTooltip(dot.team, event.clientX, event.clientY, false);
    }, 350);
  });
  els.plot.addEventListener("pointermove", function (event) {
    if (event.pointerType === "mouse" || !state.holdStart) return;
    var dx = event.clientX - state.holdStart.x;
    var dy = event.clientY - state.holdStart.y;
    if (!state.holding && Math.sqrt(dx * dx + dy * dy) > 10) {
      clearTimeout(state.holdTimer);
      state.holdStart = null;
      return;
    }
    if (state.holding) {
      var dot = nearestDot(event.clientX, event.clientY, 24);
      if (dot) showTooltip(dot.team, event.clientX, event.clientY, false);
    }
  });
  els.plot.addEventListener("pointerup", function (event) {
    if (event.pointerType === "mouse") return;
    clearTimeout(state.holdTimer);
    if (state.holding && state.tooltipTeam) {
      showTooltip(state.tooltipTeam, event.clientX, event.clientY, true);
    }
    state.holding = false;
    state.holdStart = null;
  });
  els.plot.addEventListener("touchmove", function (event) {
    if (state.holding) event.preventDefault();
  }, { passive: false });
  els.plot.addEventListener("contextmenu", function (event) {
    event.preventDefault();
  });

  document.addEventListener("pointerdown", function (event) {
    if (!els.tooltip.hidden && !els.tooltip.contains(event.target) && event.target !== els.plot && !els.plot.contains(event.target)) {
      hideTooltip();
    }
  });

  els.plot.addEventListener("keydown", function (event) {
    if (!state.data) return;
    var conferences = state.data.conferences;
    if (event.key === "ArrowRight") {
      event.preventDefault();
      state.keyboardConf = Math.min(conferences.length - 1, state.keyboardConf + 1);
      state.keyboardTeam = 0;
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      state.keyboardConf = Math.max(0, state.keyboardConf - 1);
      state.keyboardTeam = 0;
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      var members = state.data.teams
        .filter(function (team) { return team.conferenceId === conferences[state.keyboardConf].id; })
        .sort(function (a, b) { return a.rank - b.rank; });
      if (event.key === "ArrowDown") state.keyboardTeam = Math.min(members.length - 1, state.keyboardTeam + 1);
      else state.keyboardTeam = Math.max(0, state.keyboardTeam - 1);
      var team = members[state.keyboardTeam];
      if (team) {
        var metrics = chartMetrics();
        var index = state.keyboardConf;
        var x = els.plot.getBoundingClientRect().left + index * metrics.col + metrics.col / 2;
        var y = els.plot.getBoundingClientRect().top + yForRank(team.rank, metrics, state.data.teams.length);
        showTooltip(team, x, y, false);
      }
      return;
    } else if (event.key === "Enter" && state.tooltipTeam) {
      event.preventDefault();
      selectTeam(state.tooltipTeam, true);
      return;
    } else {
      return;
    }
    var membersNow = state.data.teams
      .filter(function (team) { return team.conferenceId === conferences[state.keyboardConf].id; })
      .sort(function (a, b) { return a.rank - b.rank; });
    var current = membersNow[state.keyboardTeam] || membersNow[0];
    if (current) {
      var metricsNow = chartMetrics();
      var xNow = els.plot.getBoundingClientRect().left + state.keyboardConf * metricsNow.col + metricsNow.col / 2;
      var yNow = els.plot.getBoundingClientRect().top + yForRank(current.rank, metricsNow, state.data.teams.length);
      showTooltip(current, xNow, yNow, false);
      scrollToTeam(current);
    }
  });

  function redrawChart() {
    if (state.data) drawChart();
  }

  window.addEventListener("resize", redrawChart);
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", redrawChart);
  }

  if (window.matchMedia && window.matchMedia("(pointer: coarse)").matches) {
    els.hint.hidden = false;
  }

  loadData();
})();
