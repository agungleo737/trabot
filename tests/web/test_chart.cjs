const test = require("node:test");
const assert = require("node:assert/strict");
const { geometry, priceLabel } = require("../../src/tradebot/web/assets/chart.js");

function candle(close = "102", index = 0) {
  return { timestamp: `2026-11-27T0${index}:00:00Z`, close_time: `2026-11-27T0${index + 1}:00:00Z`,
    open: "100", high: "104", low: "98", close, volume: "10" };
}

test("empty input has no chart, not a synthetic price series", () => {
  assert.equal(geometry([], []), null);
  assert.equal(geometry(null, []), null);
});

test("OHLC geometry preserves observations and price direction", () => {
  const rows = [candle("102"), candle("99", 1)];
  const chart = geometry(rows, []);
  assert.equal(chart.candles.length, 2);
  assert.equal(chart.candles[0].source.close, "102");
  assert.equal(chart.candles[0].up, true);
  assert.equal(chart.candles[1].up, false);
  assert.ok(chart.candles[0].yHigh < chart.candles[0].yLow);
  assert.ok(chart.candles[0].yClose < chart.candles[0].yOpen);
  assert.ok(chart.candles[1].x > chart.candles[0].x);
  for (const row of chart.candles) {
    for (const key of ["x", "yHigh", "yLow", "yClose", "yOpen"]) assert.ok(Number.isFinite(row[key]));
  }
});

test("constant positive prices have a finite visible plot", () => {
  const row = { ...candle(), open: "100", high: "100", low: "100", close: "100" };
  const chart = geometry([row], []);
  assert.ok(Number.isFinite(chart.candles[0].yClose));
  assert.ok(chart.candles[0].yClose > 0 && chart.candles[0].yClose < 320);
});

test("invalid or unrepresentable prices never become SVG coordinates", () => {
  for (const value of ["NaN", "Infinity", "1e999", "no", "0", "-5", null]) {
    assert.equal(geometry([{ ...candle(), close: value }], []), null);
  }
  assert.equal(geometry([{ ...candle(), low: "105" }], []), null);
  assert.equal(geometry(Array.from({ length: 121 }, () => candle()), []), null);
});

test("EMA points match candle timestamps and do not bridge missing warmup", () => {
  const rows = [candle("102"), candle("99", 1)];
  const series = rows.map((row, i) => ({ timestamp: row.timestamp, ema20: i ? "101" : null, ema50: null }));
  const chart = geometry(rows, series);
  assert.equal(chart.ema20[0], null);
  assert.ok(Number.isFinite(chart.ema20[1].y));
  assert.equal(chart.ema50[1], null);
  series[1].timestamp = "wrong";
  assert.equal(geometry(rows, series), null);
});

test("price labels do not convert precise values through floating point", () => {
  assert.equal(priceLabel("12345678901234567890.123456789"), "12,345,678,901,234,567,890.123456…");
  assert.equal(priceLabel("140.5000000"), "140.5");
  assert.equal(priceLabel("0"), "0");
  assert.equal(priceLabel(null), "—");
  assert.equal(priceLabel("not-a-number"), "—");
});
