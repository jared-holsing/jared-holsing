(function () {
  var note = document.querySelector(".visit-note");
  if (!note) return;
  var key = "visit-note:" + location.pathname;
  try {
    if (sessionStorage.getItem(key)) return;
  } catch (e) {}

  var closeButton = note.querySelector(".visit-note-close");
  function dismiss() {
    note.hidden = true;
    try { sessionStorage.setItem(key, "1"); } catch (e) {}
  }

  note.hidden = false;
  try { sessionStorage.setItem(key, "1"); } catch (e) {}
  if (closeButton) closeButton.focus();

  if (closeButton) closeButton.addEventListener("click", dismiss);
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !note.hidden) dismiss();
  });
})();
