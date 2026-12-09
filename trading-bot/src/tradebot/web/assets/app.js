(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const { geometry, priceLabel } = window.TradebotChart;
  const { technicalView } = window.TradebotTechnical;
  const svgNS = "http://www.w3.org/2000/svg";
  let loading = false;
  const timeframeText = value => ({ "1h": "1 jam", "15m": "15 menit" }[value] || "—");

  function svgElement(tag, attributes = {}, text = null) {
    const element = document.createElementNS(svgNS, tag);
    for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, String(value));
    if (text !== null) element.textContent = text;
    return element;
  }

  function setValue(id, value) {
    $(id).textContent = priceLabel(value);
    $(id).title = typeof value === "string" ? value : "";
  }

  function utcTime(value, date = false) {
    const instant = new Date(value);
    if (!Number.isFinite(instant.getTime())) return "—";
    const iso = instant.toISOString();
    return date ? iso.slice(5, 10).replace("-", "/") + " " + iso.slice(11, 16) : iso.slice(11, 16);
  }

  function axisLabel(value) {
    const number = Number(value);
    if (Math.abs(number) >= 1e7 || (number !== 0 && Math.abs(number) < .00001)) return number.toExponential(2);
    return priceLabel(number.toFixed(6));
  }

  function drawChart(candles, series) {
    const chart = geometry(candles, series);
    $("chart-drawing").replaceChildren();
    $("market-chart").toggleAttribute("hidden", !chart);
    $("chart-empty").hidden = Boolean(chart);
    if (!chart) {
      $("chart-empty-title").textContent = "Grafik belum bisa ditampilkan";
      $("chart-empty-text").textContent = "Rentang angka tidak dapat ditampilkan dengan aman. Nilai tersedia di tabel.";
      return;
    }
    const drawing = $("chart-drawing");
    for (const tick of chart.ticks) {
      drawing.append(svgElement("line", { x1: 18, y1: tick.y, x2: 875, y2: tick.y, class: "grid-line" }));
      drawing.append(svgElement("text", { x: 889, y: tick.y + 4, class: "axis-label" }, axisLabel(tick.value)));
    }
    for (const row of chart.candles) {
      const group = svgElement("g", { class: row.up ? "chart-up" : "chart-down" });
      group.append(svgElement("title", {}, `${row.source.timestamp} UTC · O ${row.source.open} · H ${row.source.high} · L ${row.source.low} · C ${row.source.close}`));
      group.append(svgElement("line", { x1: row.x, x2: row.x, y1: row.yHigh, y2: row.yLow, "stroke-width": 1 }));
      group.append(svgElement("rect", { x: row.x - chart.bodyWidth / 2, y: Math.min(row.yOpen, row.yClose), width: chart.bodyWidth, height: Math.max(1, Math.abs(row.yOpen - row.yClose)), rx: .6, "stroke-width": 0 }));
      drawing.append(group);
    }
    for (const key of ["ema20", "ema50"]) {
      let path = "", connected = false;
      for (const point of chart[key]) {
        if (!point) { connected = false; continue; }
        path += `${connected ? "L" : "M"}${point.x.toFixed(2)},${point.y.toFixed(2)} `;
        connected = true;
      }
      if (path) drawing.append(svgElement("path", { d: path, class: key + "-path" }));
    }
    drawing.append(svgElement("text", { x: 18, y: 312, class: "axis-label" }, utcTime(chart.first, true)));
    drawing.append(svgElement("text", { x: 875, y: 312, "text-anchor": "end", class: "axis-label" }, utcTime(chart.last, true) + " UTC"));
  }

  function renderCandles(rows, total) {
    const body = $("candles-body");
    body.replaceChildren();
    if (!rows.length) {
      const row = document.createElement("tr"), cell = document.createElement("td");
      cell.colSpan = 6;
      cell.className = "table-empty";
      cell.textContent = "Candle akan muncul setelah sumber data tersedia.";
      row.append(cell);
      body.append(row);
      $("candle-count").textContent = "Belum ada data";
      return;
    }
    const visible = rows.slice(-6).reverse();
    for (const candle of visible) {
      const row = document.createElement("tr");
      for (const key of ["timestamp", "open", "high", "low", "close", "volume"]) {
        const cell = document.createElement("td");
        cell.textContent = key === "timestamp" ? utcTime(candle[key], true) : priceLabel(candle[key]);
        cell.title = String(candle[key]);
        row.append(cell);
      }
      body.append(row);
    }
    $("candle-count").textContent = `${visible.length} dari ${total} candle`;
  }

  function renderTechnical(state) {
    const view = technicalView(state?.technical_summary, state?.market, state?.features);
    $("technical-status").textContent = view.available ? "Python · deskriptif" : "Python · menunggu";
    $("technical-title").textContent = view.title;
    $("technical-summary").textContent = view.summary || "Data atau indikator belum siap. Ringkasan lama tidak ditampilkan; Claude tetap belum terhubung.";
    $("technical-time").textContent = view.closedAt ? `Candle tutup ${utcTime(view.closedAt, true)} UTC · bukan prediksi harga` : "";
  }

  function clearMarket(title, description) {
    renderTechnical(null);
    $("market-name").textContent = "Belum ada pasar";
    $("last-price").textContent = "—";
    $("last-price").title = "";
    $("quote-currency").textContent = "";
    $("timeframe").textContent = "—";
    $("feature-status").textContent = "Menunggu data";
    $("feature-status").className = "feature-badge";
    $("market-caption").textContent = "Menunggu sumber data pasar.";
    $("market-chart").setAttribute("hidden", "");
    $("chart-drawing").replaceChildren();
    $("chart-empty").hidden = false;
    $("chart-empty-title").textContent = title;
    $("chart-empty-text").textContent = description;
    $("chart-limit").textContent = "";
    for (const key of ["ema20", "ema50", "atr14"]) setValue(key + "-value", null);
    $("feature-note").textContent = "Indikator dihitung Python. Belum ada sinyal trading.";
    renderCandles([], 0);
  }

  function renderState(state) {
    if (!state || state.trading_enabled !== false || state.connections?.backend !== "ready" || !state.features) throw new Error("State unavailable");
    $("error-notice").hidden = true;
    $("backend-status").textContent = "Lokal aktif";
    $("backend-dot").className = "dot ready";
    const checked = new Date(state.checked_at);
    $("checked-at").textContent = Number.isFinite(checked.getTime()) ? "Dicek " + checked.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "Waktu tidak tersedia";
    const market = state.market;
    if (!market) {
      if (state.feed?.source === "indodax_public_rest") {
        const waiting = state.features.reason_codes?.includes("not_connected");
        $("market-status").textContent = waiting ? "Mengambil data" : "Tidak tersedia";
        $("market-dot").className = "dot warning";
        $("market-source").textContent = "Indodax · BTC/IDR · 1 jam";
        $("connection-data-state").textContent = waiting ? "Mengambil data" : "Tidak tersedia";
        $("connection-data-note").textContent = "API publik, tanpa akun trading";
        clearMarket(waiting ? "Menunggu data Indodax" : "Data Indodax belum bisa dipakai", waiting ? "Sedang mengambil candle tertutup dan memeriksa waktu sumber." : "Sumber gagal, tidak valid, atau sudah basi. Harga lama tidak ditampilkan.");
        return;
      }
      const rejected = state.connections.market === "rejected";
      $("market-status").textContent = rejected ? "Data ditolak" : "Belum terhubung";
      $("market-dot").className = rejected ? "dot warning" : "dot";
      $("market-source").textContent = rejected ? "Snapshot tidak valid atau sudah basi" : "Belum ada sumber data";
      $("connection-data-state").textContent = rejected ? "Data ditolak" : "Belum terhubung";
      $("connection-data-note").textContent = rejected ? "Periksa sumber dan waktu snapshot" : "Provider belum dipilih";
      clearMarket(rejected ? "Data belum bisa dipakai" : "Belum ada data pasar", rejected ? "Snapshot tidak valid, tidak diizinkan, atau sudah basi. Tidak ada data lama yang ditampilkan." : "Grafik muncul setelah sumber data terhubung. Tidak ada harga contoh yang ditampilkan.");
      return;
    }
    if (!["local_snapshot", "indodax_public_rest"].includes(market.source) || !Array.isArray(market.candles) || !market.candles.length || !Array.isArray(state.features.series)) throw new Error("Invalid market response");
    const publicFeed = market.source === "indodax_public_rest";
    $("market-status").textContent = publicFeed ? "Indodax publik" : "Snapshot lokal";
    $("market-dot").className = publicFeed ? "dot ready" : "dot warning";
    $("market-source").textContent = publicFeed ? "REST publik · refresh 30 detik" : "File lokal, bukan feed live";
    $("connection-data-state").textContent = publicFeed ? "Read-only aktif" : "Snapshot lokal";
    $("connection-data-note").textContent = publicFeed ? "Indodax · BTC/IDR · 1 jam" : "File lokal tervalidasi";
    $("market-name").textContent = market.symbol;
    $("market-caption").textContent = publicFeed ? `Indodax · candle tutup ${utcTime(market.candles.at(-1).close_time, true)} UTC · data ${utcTime(market.available_at)} UTC` : `${market.venue} · snapshot lokal · ${utcTime(market.available_at, true)} UTC`;
    $("timeframe").textContent = timeframeText(market.timeframe);
    setValue("last-price", market.candles[market.candles.length - 1].close);
    $("quote-currency").textContent = market.symbol.split("/")[1] || "";
    const ready = state.features.status === "READY";
    const reasons = state.features.reason_codes || [];
    $("feature-status").textContent = ready ? "Indikator siap" : reasons.includes("zero_atr") ? "WAIT · ATR nol" : "WAIT · warmup";
    $("feature-status").className = ready ? "feature-badge ready" : "feature-badge";
    for (const key of ["ema20", "ema50", "atr14"]) setValue(key + "-value", state.features.latest?.[key] ?? null);
    $("feature-note").textContent = ready ? "Indikator siap dibaca, bukan sinyal atau izin order." : reasons.includes("zero_atr") ? "ATR terakhir nol. Indikator belum siap untuk analisis strategi." : `Warmup ${market.total_candles}/51 candle. Belum ada sinyal trading.`;
    $("chart-limit").textContent = `${market.candles.length} candle`;
    drawChart(market.candles, state.features.series);
    renderCandles(market.candles, market.total_candles);
    renderTechnical(state);
  }

  function renderFailure() {
    $("error-notice").hidden = false;
    $("backend-status").textContent = "Tidak merespons";
    $("backend-dot").className = "dot error";
    $("market-status").textContent = "Tidak tersedia";
    $("market-dot").className = "dot";
    $("market-source").textContent = "Status data belum bisa diperiksa";
    $("connection-data-state").textContent = "Tidak diketahui";
    $("connection-data-note").textContent = "Menunggu backend pulih";
    $("checked-at").textContent = "Pembaruan gagal";
    clearMarket("Backend belum tersedia", "Periksa server lokal, lalu tekan Muat ulang. Data lama tidak ditampilkan.");
  }

  async function refresh() {
    if (loading) return;
    loading = true;
    const button = $("refresh-button"), controller = new AbortController();
    button.disabled = true;
    button.classList.add("loading");
    button.setAttribute("aria-busy", "true");
    const timeout = setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch("/api/state", { cache: "no-store", credentials: "omit", signal: controller.signal });
      if (!response.ok) throw new Error("Backend unavailable");
      renderState(await response.json());
    } catch (_error) {
      renderFailure();
    } finally {
      clearTimeout(timeout);
      loading = false;
      button.disabled = false;
      button.classList.remove("loading");
      button.removeAttribute("aria-busy");
    }
  }

  const guide = $("connection-guide");
  for (const button of document.querySelectorAll(".guide-trigger")) button.addEventListener("click", () => guide.showModal());
  $("guide-close").addEventListener("click", () => guide.close());
  guide.addEventListener("click", event => { if (event.target === guide) { const box = guide.getBoundingClientRect(); if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) guide.close(); } });
  const navigation = [...document.querySelectorAll(".nav-link")];
  function setActive(href) {
    for (const link of navigation) {
      link.classList.toggle("active", link.hash === href);
      if (link.hash === href) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
  }
  for (const link of navigation) link.addEventListener("click", () => setActive(link.hash));
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) if (entry.isIntersecting) setActive("#" + entry.target.id);
    }, { rootMargin: "-10% 0px -50% 0px" });
    for (const link of navigation) observer.observe(document.querySelector(link.hash));
  }
  $("refresh-button").addEventListener("click", refresh);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  setInterval(() => { if (!document.hidden) refresh(); }, 15000);
  refresh();
})();
