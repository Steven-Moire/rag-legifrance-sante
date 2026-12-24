// Loaded synchronously in <head> (not inline, so the CSP needs no 'unsafe-inline'): sets the theme before the
// first paint to avoid a flash of the wrong colours. app.js takes over afterwards.
try {
  var t = localStorage.getItem("theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  document.documentElement.dataset.theme = t;
} catch (e) { /* storage blocked: keep the default theme */ }
