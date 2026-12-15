(function () {
  var buttons = document.querySelectorAll(".nav-toggle");
  buttons.forEach(function (button) {
    var root = button.closest(".site-header, .home-nav");
    button.addEventListener("click", function () {
      var open = button.getAttribute("aria-expanded") !== "true";
      button.setAttribute("aria-expanded", open ? "true" : "false");
      if (root) root.classList.toggle("is-open", open);
    });
  });
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") return;
    buttons.forEach(function (button) {
      if (button.getAttribute("aria-expanded") !== "true") return;
      button.setAttribute("aria-expanded", "false");
      var root = button.closest(".site-header, .home-nav");
      if (root) root.classList.remove("is-open");
    });
  });
})();
