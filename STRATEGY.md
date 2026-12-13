# Runup Relay

The hypothesis is that a strong bonding-curve runup can support a second leg
after a shallow pullback and returning buyers. An alternative graduation
signal requires a broader crowd and measured continuation. Signals use only
observed events; adjusted marks and account/fills control execution state.

Primary entries require age 32–7,200 slots, real reserves 16–100 SOL, price
at least 1.8× creation, and a prior 240-slot high at least 2× creation. The
latest 24 slots require three noncreator buyers across two slots, net demand
at least max(0.25 SOL, 0.75% of reserve), 65% buy share, and largest-wallet
share at most 55%. Creator sales veto 64 slots; large sells consuming at
least 10% of pre-sell real reserves veto 16 slots.

A pullback is 5–16% below the high, whose age is 4–120 slots. The subsequent
trough is at most 24 slots old. Price must recover 1.5–5.5%, with three
noncreator buyers, two buy slots, and at least 0.20 SOL net demand after
that trough. Graduation continuation instead requires reserves of at least
30 SOL and consumption of at least 55% of initial real tokens; nine buyers
across six slots over 72 slots; 70% buy share and largest-wallet share at
most 35%; four buyers across three slots in 24 slots with net demand at
least max(0.45 SOL, 1% of reserve); a 48-slot rise of 4–16%; price within
2% of the 240-slot high; and at most 6.5% rise over eight slots.

Before buying, a primary signal must persist 2–18 slots with price at
98–103% of its initial signal price and another wave of two buyers across
two slots with at least 0.10 SOL net demand. Confirmation itself is free.

Target stake is 0.32 SOL, minimum 0.06 SOL, capped at 90 bps of real reserves
and 1.2 SOL of total open/pending buy principal. At most four occupied or
pending mints are allowed, reduced to stricter hello caps; one new buy per
batch. Cash floor is 85% of initial capital plus pending and exit fee
reserves. There are at most 40 successful mints and two buy attempts per
mint, separated by at least 60 slots after rejection/failure. New buys also
stop after 160 total bot orders; exits retain unlimited retries. There are
no adds or re-entry after an actual buy. Estimated flat round-trip friction
must be at most 4% for primary and 5% for breadth trades.

Net campaign PnL includes actual buy/sell quote, paid transaction fees and
estimated full liquidation of remaining tokens. Primary full exits trigger
at −9% net loss, +32% net gain, a 9% decline from the best liquidation value
per token after a 14% gain, 64 stale slots, 300 held slots, or a 60-slot
stall below 5% gain. Creator selling, fresh large sells and portfolio risk
also trigger exits. Persistent intent survives failed/rejected sells.
Buy slippage is 350 bps; normal sell slippage is 1,500 bps and urgent sell
slippage is 3,000 bps. Consecutive sell errors add 1,000 bps up to 7,000.
Retry delay is three slots, or 16 after four errors. Liquidity can require
several partial closes, with a two-slot wait after a successful partial.

Breadth targets 26 completed distinct mints with actual buys of at least
0.01 SOL each. After 30 minutes, the due count starts at four and reaches
26 at four hours. Completed primary trips count; qualifying held/pending
opportunities reserve places without counting as completed. A position
slot is reserved for breadth when behind schedule. Only one breadth
position is active at a time. Target is 0.018 SOL, minimum 0.012 SOL, with
a 12-slot hold (eight slots after four hours), a 6% net stop, 10% take,
16-slot stale exit, and 0.075 SOL loss budget. Filled and failed breadth
transaction fees enter the budget immediately, including failed openings.

| Breadth filter | Before 2h | 2–4h | After 4h |
|---|---:|---:|---:|
| Minimum real reserve SOL | 4 | 2.5 | 1.5 |
| Minimum coin age slots | 32 | 16 | 8 |
| Buyers / buy slots over 48 slots | 4 / 3 | 3 / 2 | 2 / 2 |
| Minimum net flow SOL | 0.15 | 0.08 | 0.04 |
| Minimum buy share | 65% | 60% | 55% |
| Maximum single-wallet buy share | 45% | 60% | 75% |
| Price change over 24 slots | 0–10% | −2–12% | −4–15% |

Input block times supply elapsed seconds. If the first nonempty batch has
no block time, a fixed 0.4 seconds/slot fallback is used for pacing only.
Monotone elapsed time never consults wall clock. Unknown incoming optional
fields do not affect orders. Integer comparisons and sorted mint selection
make replies independent of hash iteration order.

Pause new buys at 8% liquidation-equity drawdown; permanently stop buying and
flatten at 12% drawdown or 88% initial equity. These triggers have margin below
the 50% competition bar, but gaps and lost liquidity can cross a trigger before
an exit lands. The official final metric remains authoritative.

Local synthetic tests check protocol, state transitions and deterministic
behavior. They do not measure profitability on market data. Final six-hour
profit, rank and minimum-mint compliance on unseen opportunities remain
unverified; the final scorer judges them after entries close.
