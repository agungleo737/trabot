# Strategy card: trend EMA crossover

Status: hypothesis for offline research only. Strategy and simulator are NOT implemented. No real market, venue, capital or live-risk policy has been approved.

## Objective and hypothesis

Test whether a simple long-only trend rule retains useful performance after realistic costs, against cash/no-trade and exposure-matched benchmarks. A negative result is acceptable. AI is not part of signal generation or risk approval.

## Fixed research definition: trend-v0.1

- Development instrument: synthetic SIM/USDT on venue paper. It is not an actual exchange listing.
- Initial timeframe: 1h, using final candles only, ordered by UTC open timestamp with explicit close_time and available_at in the eventual data layer.
- EMA20 and EMA50 of closing price. Seed each EMA with the arithmetic mean of its first N closes; thereafter alpha = 2 / (N + 1). At least 51 consecutive valid final candles are required to compare the current and prior EMA50. Before warmup or with invalid/missing/stale data: WAIT.
- ATR14: true range is max(high-low, abs(high-previous_close), abs(low-previous_close)). Start with the first 14 true ranges for which previous_close exists, then use Wilder smoothing. This definition must be tested before use.
- Entry while flat: previous EMA20 <= previous EMA50 AND current EMA20 > current EMA50, evaluated only after the current final candle is available. Otherwise WAIT. At most one position for this strategy/instrument; no pyramiding or averaging down.
- Candidate stop: decision candle close minus 2 * current ATR14. Reject nonpositive ATR, nonpositive stop, or a stop not strictly below proposed entry. This is a research rule, not a guaranteed exit price.
- Candidate expires at the next candle close. Earliest execution is the first eligible market event strictly after signal availability plus configured latency, and strictly before expiry; never at a retrospectively selected decision-candle close.
- Position size is determined later by the deterministic risk engine, bounded by available cash after shared reservations, spot holdings, fees, venue precision, exposure and policy. Revalidate stop, price, size and available cash against the executable quote. An invalid gap or minimum order yields no trade.
- While long: exit on a downward cross (previous EMA20 >= previous EMA50 AND current EMA20 < current EMA50), or on the protective stop. No short position; SELL quantity never exceeds verified available holdings.
- Stop remains fixed for this baseline. No trailing, take-profit, automatic parameter tuning or AI veto. A signal-close exit executes on the next eligible event, not a known historical close.
- A stop touched inside a candle is not evidence of a fill at the stop price. For long positions gapping below the stop, use the next executable price with adverse spread/slippage. If intrabar event order is unknowable, use the conservative supported assumption and record it; do not fabricate profitable ordering.

## Risk and execution boundaries

The bundled policy only validates conservative paper ceilings: risk fraction 0.0025, asset notional fraction 0.10, total notional fraction 0.20, two positions, daily loss fraction 0.01, drawdown fraction 0.05. All fractions refer to the shared equity source defined in the main workflow. The offline ledger now calculates account equity/PnL and shared cash reservations from explicit synthetic events. The package still does not calculate risk-based sizing, enforce these policy ceilings against an account, or submit protective orders.

Data unavailable, stale input, untrusted account state, rejected risk decision or expired signal means no new entry. AI outages must not disable protective exits in the eventual executor. No credentials or network calls are required for this milestone.

## Experiment registration gate (before the first real-data backtest)

Pending user/implementation decisions: approved real instrument and venue; data start/end and dataset hash; chronological development/validation/final holdout boundaries; fee schedule and spread/slippage model; latency, precision, minimum order, liquidity and gap assumptions; initial synthetic capital; benchmark exposure matching; trial ID and random seed if any. Freeze these in BacktestConfig and the experiment manifest before observing or optimizing results. Do not silently invent them from the synthetic example.

## Tests required before strategy implementation is accepted

- Known final-candle fixture produces the specified upward cross, downward cross and WAIT.
- Fewer than 51 valid final candles, zero ATR and gaps reject new entry.
- Appending future candles does not alter previous indicators/signals (prefix invariance).
- Signal-close cannot fill on that close; latency and expiry are respected.
- Gap/stop fill assumptions include costs and never assume an unknowable favorable sequence.
- No short/oversell, no duplicate entry, no spending another strategy's reserved cash.

## Evaluation and falsification

Report every trial, net costs, equity curve, drawdown, exposure, turnover, fills and limitations. Compare with cash, exposure-defined buy-and-hold and the same deterministic strategy without AI. Do not select by win rate alone or tune on final holdout. Reject the hypothesis if costs erase the edge or small parameter changes destroy the result. No profitability claim has been tested or made.
