# Hermes Trading

**A local-first, paper-only cryptocurrency portfolio simulator built around a rules-based RSI strategy, explicit risk limits, and auditable state.**

> **Status:** experimental / paper trading only. This repository does not execute live orders. Nothing in the configured return targets is a promise or forecast of performance.

## Overview

Hermes Trading processes closed one-minute spot-market candles, evaluates a long-only RSI strategy across a configurable set of USDT pairs, and maintains a persistent simulated portfolio. It also collects auxiliary on-chain, news, and macro data so that each run can expose a broader market context in its heartbeat state.

The current strategy is deterministic. Although the project contains portfolio scoring and configuration for periodic reflection, **automated strategy reflection and self-modification are currently disabled**. The auxiliary context feeds are collected and reported; they do not currently drive the RSI entry/exit decisions.

## Current capabilities

- Paper-only execution mode, enforced at startup.
- Binance Spot one-minute OHLC candles for configured USDT pairs.
- Long entries based on RSI(14), with configurable exit RSI and stop-loss.
- Portfolio-level accounting with fees, slippage, position sizing, and drawdown monitoring.
- Persistent portfolio state, JSONL closed-trade export, heartbeat/status output, and a single-worker lock.
- Auxiliary context adapters for on-chain data, crypto news, and the US Federal Reserve's DFF rate.
- Retry/backoff for transient data-source failures, schema validation, and circuit-breaker behavior.
- Offline checks for portfolio behavior, risk halts, schema validation, and restart consistency.

## Architecture

```text
                    ┌────────────────────────┐
                    │ hermes_trading.run     │
                    │ CLI / configuration   │
                    └───────────┬────────────┘
                                │
                    ┌───────────▼────────────┐
                    │      loop.worker       │
                    │ polling, validation,   │
                    │ persistence, heartbeat │
                    └──────┬───────┬─────────┘
                           │       │
             ┌─────────────┘       └─────────────────────┐
             ▼                                           ▼
  ┌─────────────────────────┐              ┌──────────────────────────┐
  │ Data adapters           │              │ Portfolio engine         │
  │ • Binance Spot candles  │              │ • RSI calculation        │
  │ • On-chain              │              │ • Entry / exit rules     │
  │ • Crypto news           │              │ • Fees and slippage      │
  │ • FRED macro data       │              │ • Stops and drawdown     │
  └─────────────────────────┘              └────────────┬─────────────┘
                                                        │
                                             ┌──────────▼───────────┐
                                             │ Persistent state     │
                                             │ portfolio.json       │
                                             │ trades.jsonl         │
                                             │ heartbeat.json       │
                                             └──────────────────────┘
```

### Main modules

| Module | Responsibility |
|---|---|
| `run.py` | CLI entry point; validates the requested USDT pairs and starts the worker. |
| `loop.py` | Coordinates data requests, retries, schema checks, portfolio updates, persistence, heartbeat, and worker locking. |
| `portfolio.py` | Calculates RSI and applies the portfolio's entry, exit, stop-loss, and drawdown rules. |
| `score.py` | Calculates realized return, drawdown, annualized daily Sharpe, and the configured evaluation score. |
| `adapters/` | Retrieves market, on-chain, news, and macro context from external sources. |
| `state/*.yaml` | Strategy parameters and evaluation objectives. |

## Strategy configuration

The default configuration lives in `state/strategy.yaml`:

| Parameter | Default | Meaning |
|---|---:|---|
| Entry indicator | RSI | Relative Strength Index |
| Entry threshold | 30 | Open a long when RSI is at or below 30 |
| RSI period | 14 | RSI lookback period |
| Exit RSI | 50 | Close a position when RSI reaches or exceeds 50 |
| Direction | Long | Long positions only |
| Stop-loss | 2% | Stop relative to entry price |
| Position size | 0.5R | Risk budget expressed as a fraction of 1R |
| Initial simulated capital | 1,000 USDT | Starting portfolio balance |
| Fee per side | 0.10% | Applied on entry and exit |
| Slippage per side | 0.05% | Applied on entry and exit |

In the portfolio engine, **1R is defined as 1% of current equity**. Each position's risk budget is therefore 0.5% of equity before cost adjustments, and notional exposure is also capped at an equal share of portfolio equity per configured asset. Actual position cost is additionally constrained by available cash and the estimated stop-loss cost.

The default asset universe in `state/goal.yaml` is:

- `BTC/USDT`
- `ETH/USDT`
- `SOL/USDT`

You can override the asset list from the command line.

## Risk controls

- **Paper-only guard:** startup rejects any mode other than `paper`.
- **Per-position stop:** positions have a configured 2% stop-loss.
- **Portfolio drawdown halt:** the worker halts and closes open simulated positions when drawdown reaches the configured 20% limit.
- **Position sizing:** each position is limited by the risk budget, available cash, and equal-share portfolio cap.
- **Execution costs:** entry and exit calculations include configured fees and slippage.
- **Data integrity:** invalid response schemas or inconsistent candle sequences stop processing rather than silently updating the portfolio.
- **Worker exclusivity:** a file lock prevents multiple workers from modifying the same local portfolio simultaneously.

These are simulation controls, not guarantees against loss or execution differences in real markets.

## Data sources

| Data | Source | Current use |
|---|---|---|
| One-minute OHLC candles | Binance Spot public market-data endpoint; authenticated Binance endpoint when an API key is configured | Drives RSI signals and simulated fills |
| On-chain context | Glassnode when configured; otherwise Blockstream | Included in heartbeat context |
| News context | NewsAPI when configured; otherwise CoinDesk RSS | Included in heartbeat context |
| Macro context | FRED API when configured; otherwise FRED CSV graph endpoint | Includes the DFF rate in heartbeat context |

The auxiliary feeds are informational in the current implementation; they are not yet inputs to the trading signal.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) for dependency and environment management
- Internet access for the configured market and context data sources

The project dependencies include `ccxt`, `httpx`, `numpy`, `pandas`, `PyYAML`, `rich`, `yfinance`, and `aiofiles`.

## Getting started

### 1. Clone the repository

```bash
git clone https://github.com/asifer2005/hermes-trading.git
cd hermes-trading
```

### 2. Install dependencies

```bash
uv sync --locked
```

### 3. Review the configuration

Inspect and adjust:

- `state/strategy.yaml` — RSI settings, stop-loss, sizing, fees, slippage, and starting capital.
- `state/goal.yaml` — asset universe and portfolio evaluation objectives.

The configured 30-day target return, Sharpe target, and drawdown limit are evaluation parameters only; they are not expected or guaranteed outcomes.

### 4. Run one paper-trading cycle

```bash
uv run python -m hermes_trading.run --once
```

### 5. Start the continuous paper worker

```bash
uv run python -m hermes_trading.run
```

The worker polls on a one-minute cadence until it is stopped or a configured halt condition is reached. Use `Ctrl+C` to stop it.

To select a different set of pairs:

```bash
uv run python -m hermes_trading.run --asset BTC/USDT ETH/USDT
```

Use distinct pairs quoted in USDT. The saved portfolio is tied to its asset list; changing that list requires a separate state/portfolio reset rather than reusing an incompatible ledger.

## Configuration and API keys

Optional credentials can be supplied in a root `.env` file. Do not commit this file.

| Variable | Purpose |
|---|---|
| `EXCHANGE_API_KEY` | Uses the authenticated Binance market-data endpoint. The current adapter does not submit orders. |
| `GLASSNODE_API_KEY` | Enables Glassnode active-address data; otherwise Blockstream is used. |
| `NEWS_API_KEY` | Enables NewsAPI; otherwise CoinDesk RSS is used. |
| `FRED_API_KEY` | Enables the FRED observations API; otherwise the public FRED CSV endpoint is used. |
| `HERMES_TRADING_MODE` | Must remain `paper`; other values are rejected. |

The default mode is paper trading. Keep credentials private and use read-only API permissions wherever an external provider supports them.

## State and generated files

Runtime state is stored under `state/` and is excluded from Git, except for the tracked YAML configuration files.

| File | Purpose |
|---|---|
| `portfolio.json` | Persistent portfolio snapshot, including cash, equity, open positions, closed trades, and halt state. |
| `trades.jsonl` | Rebuilt export of closed simulated trades, one JSON object per line. |
| `heartbeat.json` | Latest worker status, data-source context/failures, equity, and portfolio metrics. |
| `worker.lock` | Lock used to prevent concurrent workers. |

Back up the runtime state before changing strategy parameters or performing manual state maintenance.

## Validation

Run the offline local checks with:

```bash
uv run python check_local.py
```

The check uses synthetic data and temporary state to exercise portfolio accounting, stop/drawdown behavior, schema validation, scoring, and restart consistency. It does not validate profitability or guarantee live-market behavior.

## Docker

A `Dockerfile` is included. It installs dependencies with the committed lockfile, seeds the YAML configuration, and starts the paper worker. Its startup command expects a persistent volume mounted at `/app/state` and the environment variable `RAILWAY_VOLUME_MOUNT_PATH=/app/state`. No live deployment is implied by the presence of this Dockerfile.

## Learning and roadmap status

The repository currently includes:

- A portfolio scoring function based on realized return, Sharpe, and drawdown.
- Goal/configuration fields for periodic evaluation and one-variable-at-a-time experimentation.
- A `REFLECTIONS_ENABLED` flag that is currently `False`.

It does **not** currently implement an active autonomous agent team, automated reflection cycles, or automatic strategy mutation. The on-chain, news, and macro adapters currently collect context rather than make trading decisions.

## Disclaimer

Hermes Trading is an experimental software project for development and paper-trading research. It is not financial advice. Cryptocurrency markets are volatile, simulated fills differ from real execution, and backtests or paper results do not establish future performance. **Do not use this project to trade real funds.**

## License

No license is currently declared in this repository. Unless a license is added, standard copyright restrictions apply.
