(function () {
  var header = document.querySelector(".site-header");
  var bar = document.querySelector(".read-progress span");
  var issue = document.querySelector(".issue");
  var links = Array.prototype.slice.call(document.querySelectorAll(".toc a[href^='#']"));
  var sections = links.map(function (link) {
    return document.querySelector(link.getAttribute("href"));
  });

  function measure() {
    if (!header) return;
    document.documentElement.style.setProperty("--header-h", header.offsetHeight + "px");
  }

  function progress() {
    if (!bar || !issue) return;
    var total = issue.offsetHeight - window.innerHeight;
    var scrolled = Math.min(Math.max(-issue.getBoundingClientRect().top, 0), Math.max(total, 0));
    bar.style.width = (total > 0 ? (scrolled / total) * 100 : 0) + "%";
  }

  function spy() {
    var line = (header ? header.offsetHeight : 0) + 96;
    var current = -1;
    sections.forEach(function (section, index) {
      if (section && section.getBoundingClientRect().top <= line) current = index;
    });
    links.forEach(function (link, index) {
      if (index === current) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    });
  }

  measure();
  progress();
  spy();
  window.addEventListener("resize", function () { measure(); progress(); spy(); });
  window.addEventListener("scroll", function () { progress(); spy(); }, { passive: true });
})();
