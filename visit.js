(function () {
  var note = document.querySelector(".visit-note");
  if (!note) return;
  var closeButton = note.querySelector(".visit-note-close");

  document.body.style.overflow = "hidden";
  if (closeButton && closeButton.focus) closeButton.focus({ preventScroll: true });

  function dismiss() {
    note.hidden = true;
    document.body.style.overflow = "";
  }

  if (closeButton) closeButton.addEventListener("click", dismiss);
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !note.hidden) dismiss();
  });
})();
