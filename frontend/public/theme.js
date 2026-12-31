(() => {
  const query = matchMedia("(prefers-color-scheme: dark)");
  function apply() {
    let mode = "system",
      locale = "en";
    try {
      mode = localStorage.getItem("rumbo.theme") || mode;
      locale = localStorage.getItem("rumbo.locale") || locale;
    } catch {}
    document.documentElement.dataset.theme =
      mode === "system" ? (query.matches ? "dark" : "light") : mode;
    document.documentElement.lang = locale;
    document.documentElement.dir = locale === "he" ? "rtl" : "ltr";
  }
  apply();
  query.addEventListener("change", apply);
  window.addEventListener("storage", apply);
  window.addEventListener("rumbo-theme", apply);
})();
