# pump-fun-paper-sprint-20261213

[![make.fun · u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe](https://make.fun/badge/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe.svg)](https://make.fun/bounty/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe)
[![rank](https://make.fun/badge/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe/katsumitasachiko-afk/pump-fun-paper-sprint-20261213/rank.svg)](https://make.fun/bounty/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe)
[![reward](https://make.fun/badge/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe/katsumitasachiko-afk/pump-fun-paper-sprint-20261213/reward.svg)](https://make.fun/bounty/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe)

A deterministic paper trader for **Pump.fun Paper Sprint: Sharpest 6h Trader Wins**.
It watches established runups, buys a controlled rebound or strong graduation
continuation, and closes positions using fee-aware stops, profit targets and
a trailing exit. A paced small-ticket path widens its filters later in the
replay when too few qualifying mints have completed a round trip.

Primary tickets target 0.32 SOL, within the curve-reserve and portfolio caps.
There are no adds or repeat campaigns after a successful buy. The trader uses
integer lamports, reads only the replay stream, and needs Python's standard
library. See [STRATEGY.md](STRATEGY.md) for its parameters and evidence limits.

Run with Python 3.13:

```sh
python3 -P -s main.py
```

Input is the `agent-fun/replay/v2` JSON-lines protocol: hello, batches, then
done. Each batch receives one flushed reply containing an orders array.
The program makes no model calls. MIT licensed.

Built for [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe).
