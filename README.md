# Settle

**Prediction markets that resolve themselves — and prove it.**

![Settle demo](docs/demo.gif)

*30-second walkthrough: [docs/demo.mp4](docs/demo.mp4) · live board: https://qhuanwrites.github.io/settle/*

Every market is a plain JSON rule about a Solana price:

```json
{
  "id": "sol-75-dec10",
  "question": "Will SOL be at or above $75.00 at 2026-12-10 00:00 UTC?",
  "asset": "SOL",
  "jup_mint": "So11111111111111111111111111111111111111112",
  "comparator": ">=",
  "threshold": 75.0,
  "deadline": "2026-12-10T00:00:00Z"
}
```

When the deadline passes, the resolver:

1. reads the price from **Jupiter's on-chain aggregator** and keeps the **Solana slot** it was computed at,
2. asks the chain itself (`getSlot`, `getBlockTime`) what slot the network was on at that moment, so the
   timestamp is not ours to invent,
3. cross-checks the price against a second source,
4. writes a resolution record (price, both slots, chain timestamps, sources),
5. hashes the record with SHA-256 and publishes the digest next to the outcome.

Anyone can re-hash the record and check that nothing was edited after the fact. There is no committee, no
discretion and no "trust us" — the rule is public before the outcome is known, and the evidence is public after.

Two kinds of market are supported: an **absolute** strike (`SOL >= 75`) and a **relative** one
(`SOL higher than when this market opened`). For the relative kind the opening price is captured on the first
tick and frozen into the rule, with the slot it was read at — so a market can be opened without knowing the
price in advance and still cannot be moved afterwards.

## Model vs history

Every market carries a model probability. [`calibrate.py`](calibrate.py) asks the same question the other way
round: over the last 180 daily closes of that asset (Coingecko), how often did it actually move at least as far
as the strike requires in the time that is left? The two numbers are published side by side on
[`/calibration.html`](https://qhuanwrites.github.io/settle/calibration.html), including the gap.

The model is drift-free, so a trending asset is exactly where the two disagree — today BONK is the outlier
(model 47%, history 26%). That gap is the model's blind spot, and it is on the page rather than in a footnote.

## Why this exists

Prediction markets live or die on resolution. Every market that has ever been disputed — "what counts as
'above'?", "which exchange?", "what if the API is down?" — lost users that never came back. Settle makes the
rule machine-readable *before* the market opens, so the only thing left to argue about is the price, and the
price comes with a slot number.

## What's in the box

| file | what it does |
| --- | --- |
| `markets.json` | the market specs — the only thing a market creator edits |
| `settle.py` | captures prices, resolves due markets, writes `data/state.json` |
| `calibrate.py` | compares every open market's model probability with the asset's own 180-day history |
| `render.py` | builds the static site in `web/` |
| `verify.py` | re-hashes every published resolution and fails if one was edited |
| `.github/workflows/settle.yml` | runs every 10 minutes on GitHub Actions and redeploys Pages |

No server, no database, no cron box: the whole product is a repo plus a scheduled job.

## Create a market

Open https://qhuanwrites.github.io/settle/create.html, pick an asset, a strike and a deadline, and the page
writes the exact JSON rule for you — then opens a GitHub issue with it. The rule is public before the outcome
is known, which is the whole point.

## Use it as an API

The board is also a JSON feed, refreshed every 10 minutes:

```
https://qhuanwrites.github.io/settle/state.json
```

Each market carries `spot`, `slot`, `prob`, `seconds_left` and — once resolved — the full `proof` object with
its digest. Any wallet, bot or front end can read it without a key.

## Run it yourself

```bash
python settle.py          # capture prices, resolve what is due, rebuild web/
open web/index.html
```

Python 3.10+. No dependencies outside the standard library.

## The odds

The number next to each market is a lognormal model estimate — the same shape a pm-AMM prices towards:
the further spot is from the strike, and the less time is left, the closer the odds get to 0 or 1.
Volatility is the asset's own 30-day realised volatility, not a guess.

It is a *model*, not a quote. The point of the board is that the resolution rule is exact even when the
probability is approximate.

The board also refreshes itself in the browser: every page pulls the live Jupiter price on load, so the spot
and the odds are current even between the ten-minute ticks. The scheduled job is what makes the *record* —
the resolution, the slot and the digest — not what makes the page move.

## Status

Live board: https://qhuanwrites.github.io/settle/

Built for the Solana Foundation *Perps and Prediction Markets* hackathon, December 2026.
