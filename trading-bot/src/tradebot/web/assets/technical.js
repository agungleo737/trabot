/* Validate a Python report against the exact displayed market and feature set. */
((root, factory) => {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.TradebotTechnical = api;
})(typeof window === "undefined" ? globalThis : window, () => {
  "use strict";
  const unavailable = () => ({ available: false, title: "Menunggu data", summary: null, closedAt: null });
  const decimal = value => typeof value === "string" && value.length <= 256 &&
    /^\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$/.test(value) && /[1-9]/.test(value.split(/[eE]/)[0]);
  const sameTime = (left, right) => typeof left === "string" && typeof right === "string" &&
    Number.isFinite(Date.parse(left)) && Date.parse(left) === Date.parse(right);

  function technicalView(report, market, features) {
    if (!report || !market || !features || report.version !== "technical-summary-v1" || report.source !== "python" ||
        report.trading_enabled !== false || report.status !== "DESCRIPTIVE" || features.status !== "READY" ||
        !["up", "down", "flat", "mixed"].includes(report.trend) || !Array.isArray(report.reason_codes) || report.reason_codes.length ||
        typeof report.title !== "string" || !report.title.length || report.title.length > 80 ||
        typeof report.summary !== "string" || !report.summary.length || report.summary.length > 512 ||
        report.snapshot_id !== market.snapshot_id || report.feature_version !== features.version ||
        report.market?.venue !== market.venue || report.market?.symbol !== market.symbol ||
        !sameTime(report.available_at, market.available_at) || !Array.isArray(market.candles) || !market.candles.length ||
        !features.latest || !Array.isArray(report.evidence) || report.evidence.length !== 5) return unavailable();
    const candle = market.candles[market.candles.length - 1];
    if (!sameTime(report.candle_closed_at, candle.close_time) || !sameTime(report.candle_closed_at, features.latest.close_time)) return unavailable();
    const expected = [["price:close", candle.close], ["feat:ema20", features.latest.ema20],
                      ["feat:ema50", features.latest.ema50], ["feat:atr14", features.latest.atr14], ["derived:atr_pct", null]];
    for (let index = 0; index < expected.length; index++) {
      const [id, value] = expected[index], item = report.evidence[index];
      if (!item || item.source_id !== id || !decimal(item.value) || item.unit !== (index === 4 ? "percent" : "quote") ||
          (value !== null && item.value !== value)) return unavailable();
    }
    return { available: true, title: report.title, summary: report.summary, closedAt: report.candle_closed_at };
  }
  return { technicalView };
});
