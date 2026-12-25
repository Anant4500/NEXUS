/*
 * Resolve the theme before first paint.
 *
 * Without this the page would render in the default light palette for a frame
 * and then flip: a white flash in a dark room. It is a file of its own, and
 * not written into index.html, because the live site does not run scripts that
 * stand inside a page.
 */
(function () {
  try {
    var pref = localStorage.getItem('nexus.theme') || 'system';
    var dark =
      pref === 'dark' ||
      (pref === 'system' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
    var theme = dark ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', theme);
    document.documentElement.style.colorScheme = theme;
  } catch (e) {
    document.documentElement.setAttribute('data-theme', 'light');
  }
})();
