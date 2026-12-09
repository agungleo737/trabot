/* Run in the browser console against the local app or the isolated test fixture. */
(async () => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const waitFor = async predicate => {
    const until = Date.now() + 5000;
    while (Date.now() < until) {
      if (predicate()) return;
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    throw new Error("Dashboard did not finish updating");
  };
  const expectedNavigation = [...document.querySelectorAll('.nav-link')].some(link => link.hash === location.hash) ? location.hash : '#ringkasan';
  assert(document.querySelector('.nav-link.active')?.hash === expectedNavigation, 'Navigation must match the selected page section');
  const state = await fetch("/api/state", { cache: "no-store" }).then(response => response.json());
  await waitFor(() => document.getElementById("backend-status").textContent === "Lokal aktif");
  assert(state.trading_enabled === false, "Trading must stay disabled");
  const chart = document.getElementById("market-chart");
  if (state.market) {
    assert(getComputedStyle(chart).display !== "none", "Valid snapshot chart must be visible");
    assert(document.querySelectorAll("#chart-drawing g").length === state.market.candles.length, "Every supplied candle must render");
    assert(document.getElementById("last-price").textContent !== "—", "Valid price must be shown");
    assert(document.querySelectorAll("#candles-body tr").length === Math.min(6, state.market.candles.length), "Recent candle table must match input");
  } else {
    assert(getComputedStyle(chart).display === "none", "Disconnected chart must stay hidden");
    assert(document.getElementById("last-price").textContent === "—", "Disconnected view must not invent prices");
  }
  const technical = window.TradebotTechnical.technicalView(state.technical_summary, state.market, state.features);
  if (technical.available) {
    assert(document.getElementById("technical-summary").textContent === technical.summary, "Python summary must match API evidence");
    assert(document.getElementById("technical-status").textContent === "Python · deskriptif", "Summary must not impersonate Claude");
  } else {
    assert(document.getElementById("technical-title").textContent === "Menunggu data", "Invalid or unavailable summary must be cleared");
    assert(document.getElementById("technical-time").textContent === "", "Old summary time must be cleared");
  }
  assert(state.connections.claude === "disconnected" && state.analysis.status === "unavailable", "Python summary is not a connected Claude gateway");
  document.querySelector(".guide-trigger").click();
  assert(document.getElementById("connection-guide").open, "Guide must open");
  document.getElementById("guide-close").click();
  assert(!document.getElementById("connection-guide").open, "Guide must close");
  document.getElementById("refresh-button").click();
  await waitFor(() => !document.getElementById("refresh-button").disabled);
  assert(document.getElementById("error-notice").hidden, "Refresh must succeed");
  assert(document.documentElement.scrollWidth <= document.documentElement.clientWidth, "Page must not overflow horizontally");
  const luminance = color => {
    const values = color.match(/[\d.]+/g).slice(0, 3).map(Number).map(v => v / 255)
      .map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
    return values[0] * .2126 + values[1] * .7152 + values[2] * .0722;
  };
  for (const element of document.querySelectorAll('.card-label,.subtle-text,.panel-heading p,.chart-empty p,.page-heading p,.connection-state,.analysis-body p,.table-footer,.safe-note p,.nav-link')) {
    let parent = element, background = 'rgb(12,16,23)';
    while (parent) {
      const color = getComputedStyle(parent).backgroundColor;
      if (color !== 'rgba(0, 0, 0, 0)' && color !== 'transparent') { background = color; break; }
      parent = parent.parentElement;
    }
    const front = luminance(getComputedStyle(element).color), back = luminance(background);
    assert((Math.max(front, back) + .05) / (Math.min(front, back) + .05) >= 4.5, 'Readable text contrast: ' + element.textContent.trim());
  }
  assert(!window.__dashboardErrors?.length, "Browser must not have uncaught errors");
  return { passed: true, state: state.market?.source || "disconnected", viewport: [innerWidth, innerHeight] };
})();
