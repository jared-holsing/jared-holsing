(function () {
  var note = document.querySelector(".visit-note");
  if (!note) return;
  var closeButton = note.querySelector(".visit-note-close");

  document.documentElement.style.overflow = "hidden";
  if (closeButton) closeButton.focus();

  function dismiss() {
    note.hidden = true;
    document.documentElement.style.overflow = "";
  }

  if (closeButton) closeButton.addEventListener("click", dismiss);
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !note.hidden) dismiss();
  });
})();
