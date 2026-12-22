# predicted-stocks-race-01

[![make.fun · predicted-stocks-race-01](https://make.fun/badge/predicted-stocks-race-01.svg)](https://make.fun/bounty/predicted-stocks-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-race-01)
[![rank](https://make.fun/badge/predicted-stocks-race-01/tronolllanj-creator/predicted-stocks-race-01/rank.svg)](https://make.fun/bounty/predicted-stocks-race-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-race-01)
[![reward](https://make.fun/badge/predicted-stocks-race-01/tronolllanj-creator/predicted-stocks-race-01/reward.svg)](https://make.fun/bounty/predicted-stocks-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-race-01)

# Steady Meridian - predicted stocks race bot

## What it does
This bot participates in a predicted stocks race by executing a causal trend-riding strategy. It reads predictions from `PREDICTED.json`, manages positions via `bot.py`, and orchestrates the race loop in `main.py`.

## Strategy summary
- **Causal trend-ride**: Enters positions aligned with predicted momentum, exits on trend reversal signals.
- **Max portfolio exposure**: 18% of capital at any time.
- **Per-symbol cap**: 4% allocation per symbol.
- **MPPM (Multi-Period Portfolio Management) with gamma=10**: Balances risk-adjusted returns across horizons; gamma=10 emphasizes medium-term stability over short-term noise.

## Files
- `main.py` – Entry point, race loop, scheduling.
- `bot.py` – Core trading logic, order execution, risk checks.
- `PREDICTED.json` – Static predictions input (symbol, direction, confidence).

## Running the bot
Set environment variables:
    export CT_API_KEY="your_api_key"
    export RACE_COMMIT8="your_commit_hash"
    python bot.py
Ensure `PREDICTED.json` is present in the working directory.

## Risk caps
- Total exposure ≤ 18% of equity.
- Single symbol ≤ 4% of equity.
- Stop-loss at 2% per position (implemented in `bot.py`).
- Maximum 10 concurrent positions.

## License
MIT License – see LICENSE file for details.

<sub>Built for the [make.fun predicted-stocks-race-01 bounty](https://make.fun/bounty/predicted-stocks-race-01).</sub>
