(function (root, factory) {
  "use strict";
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.TradebotChart = factory();
})(globalThis, function () {
  "use strict";

  function priceLabel(value) {
    if (typeof value !== "string") return "—";
    const match = value.match(/^(-?)(\d+)(?:\.(\d+))?$/);
    if (!match) return /^-?\d+(?:\.\d+)?[eE][+-]?\d+$/.test(value) ? value : "—";
    const whole = match[2].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    const fraction = (match[3] || "").replace(/0+$/, "");
    return match[1] + whole + (fraction ? "." + fraction.slice(0, 6) : "") + (fraction.length > 6 ? "…" : "");
  }

  function geometry(candles, series) {
    if (!Array.isArray(candles) || !candles.length || candles.length > 120 || !Array.isArray(series)) return null;
    if (series.length && (series.length !== candles.length || series.some((point, i) => point.timestamp !== candles[i].timestamp))) return null;
    const numeric = [];
    for (const candle of candles) {
      const row = {};
      for (const key of ["open", "high", "low", "close"]) {
        if (typeof candle[key] !== "string") return null;
        const n = Number(candle[key]);
        if (!Number.isFinite(n) || n <= 0) return null;
        row[key] = n;
      }
      if (row.low > Math.min(row.open, row.close) || row.high < Math.max(row.open, row.close)) return null;
      numeric.push(row);
    }
    const values = numeric.flatMap(row => [row.high, row.low]);
    for (const point of series) {
      for (const key of ["ema20", "ema50"]) {
        if (point[key] == null) continue;
        const n = Number(point[key]);
        if (typeof point[key] !== "string" || !Number.isFinite(n) || n <= 0) return null;
        values.push(n);
      }
    }
    const min = Math.min(...values), max = Math.max(...values);
    const padding = Math.max((max - min) * .1, max * .006) || 1;
    const low = min - padding, high = max + padding, span = high - low;
    if (!Number.isFinite(span) || span <= 0) return null;
    const left = 18, right = 875, top = 17, bottom = 286;
    const slot = (right - left) / candles.length;
    const x = i => left + slot * (i + .5);
    const y = value => bottom - (value - low) / span * (bottom - top);
    const rows = numeric.map((row, i) => ({
      x: x(i), yOpen: y(row.open), yClose: y(row.close), yHigh: y(row.high), yLow: y(row.low),
      up: row.close >= row.open, source: candles[i],
    }));
    const line = key => candles.map((_, i) => series[i]?.[key] == null ? null : { x: x(i), y: y(Number(series[i][key])) });
    return {
      candles: rows, ema20: line("ema20"), ema50: line("ema50"), bodyWidth: Math.min(10, slot * .58),
      ticks: Array.from({ length: 5 }, (_, i) => ({ y: top + i * (bottom - top) / 4, value: String(high - span * i / 4) })),
      first: candles[0].timestamp, last: candles[candles.length - 1].timestamp,
    };
  }
  return { geometry, priceLabel };
});
