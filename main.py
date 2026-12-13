#!/usr/bin/env python3
"""Causal runup/pullback trader for the agent-fun/replay/v2 JSON-line stream."""

import json
import sys
from collections import Counter, deque


SOL = 1_000_000_000
BP = 10_000
PRECISION = 10**24
NATIVE = "11111111111111111111111111111111"
QUALIFY = 10_000_000


def reserves(payload):
    names = ("virtual_quote_reserves", "virtual_token_reserves",
             "real_quote_reserves", "real_token_reserves")
    return tuple(int(payload.get(name, 0)) for name in names)


def marginal(state):
    return state[0] * PRECISION // state[1] if state[1] > 0 else 0


def fee_on(amount, rate):
    return (amount * rate + 9999) // 10000


def cash_out(tokens, state, fee_pair, transaction):
    virtual_sol, virtual_tokens, liquid_sol, _ = state
    if tokens <= 0 or min(virtual_sol, virtual_tokens, liquid_sol) <= 0:
        return 0
    gross = min(liquid_sol, virtual_sol * tokens // (virtual_tokens + tokens))
    return max(0, gross - sum(fee_on(gross, rate) for rate in fee_pair) - transaction)


def preview_entry(budget, state, fee_pair, transaction):
    """Return actual spend and flat liquidation after the hypothetical own buy."""
    virtual_sol, virtual_tokens, liquid_sol, available_tokens = state
    if min(virtual_sol, virtual_tokens, available_tokens) <= 0:
        return 0, 0
    curve_input = budget * BP // (BP + sum(fee_pair))
    while curve_input + sum(fee_on(curve_input, x) for x in fee_pair) > budget:
        curve_input -= 1
    if curve_input < 2:
        return 0, 0
    acquired = min(available_tokens,
                   (curve_input - 1) * virtual_tokens // (virtual_sol + curve_input - 1))
    if acquired <= 0 or acquired >= virtual_tokens:
        return 0, 0
    if acquired == available_tokens:
        curve_input = acquired * virtual_sol // (virtual_tokens - acquired) + 1
    spent = curve_input + sum(fee_on(curve_input, x) for x in fee_pair)
    changed = (virtual_sol + curve_input, virtual_tokens - acquired,
               liquid_sol + curve_input, available_tokens - acquired)
    return spent, cash_out(acquired, changed, fee_pair, transaction)


class Coin:
    def __init__(self, created):
        self.birthday = int(created["slot"])
        self.founder = created.get("creator", "")
        self.curve = reserves(created)
        self.first_price = marginal(self.curve)
        self.initial_tokens = self.curve[3]
        self.prints = deque(maxlen=2400)
        self.prices = deque([(self.birthday, self.first_price)], maxlen=2401)
        self.last = self.birthday
        self.last_side = False
        self.fee_pair = (0, 0)
        self.founder_sale = -10**15
        self.drain = -10**15
        self.complete = False

    def observe(self, event):
        at = int(event["slot"])
        amount = int(event.get("quote_amount", "0"))
        buying = bool(event["is_buy"])
        user = event.get("user", "")
        self.curve = reserves(event)
        self.last, self.last_side = at, buying
        self.fee_pair = (int(event.get("fee_basis_points", 0)),
                         int(event.get("creator_fee_basis_points", 0)))
        self.prints.append((at, buying, user, amount))
        self.prices.append((at, marginal(self.curve)))
        if not buying:
            if user == self.founder:
                self.founder_sale = at
            if amount * BP >= (self.curve[2] + amount) * 1000:
                self.drain = at
        boundary = at - 600
        while self.prints and self.prints[0][0] < boundary:
            self.prints.popleft()
        while len(self.prices) > 1 and self.prices[1][0] < boundary:
            self.prices.popleft()

    def demand(self, after):
        buy_total = sell_total = 0
        wallets, slots, amounts = set(), set(), Counter()
        for at, buying, user, quote in reversed(self.prints):
            if at <= after:
                break
            if buying:
                buy_total += quote
                amounts[user] += quote
                if user and user != self.founder:
                    wallets.add(user)
                    slots.add(at)
            else:
                sell_total += quote
        return (buy_total, sell_total, len(wallets), len(slots),
                max(amounts.values(), default=0))

    def anchor(self, cutoff):
        for at, value in reversed(self.prices):
            if at <= cutoff:
                return value
        return 0

    def progress(self):
        if self.initial_tokens <= 0:
            return 0
        return max(0, BP - self.curve[3] * BP // self.initial_tokens)


class Campaign:
    def __init__(self, lane):
        self.lane = lane
        self.awaiting = ""
        self.open_slot = -1
        self.buy_quote = 0
        self.outlay = 0
        self.receipts = 0
        self.network_paid = 0
        self.peak_unit = 0
        self.trail_armed = False
        self.exit_reason = ""
        self.next_try = 0
        self.buy_attempts = 0
        self.sell_errors = 0
        self.finished = False


class Sprint:
    def __init__(self, greeting):
        if greeting.get("protocol") != "agent-fun/replay/v2":
            raise ValueError("Unsupported replay protocol")
        fees, caps = greeting["fees"], greeting["caps"]
        self.tx_cost = int(fees["base_fee_lamports"]) + int(fees["priority_fee_lamports"])
        self.defaults = (int(fees["protocol_bps_fallback"]),
                         int(fees["creator_bps_fallback"]))
        self.position_limit = min(4, int(caps["max_open_positions"]))
        self.order_limit = min(16, int(caps["max_orders_per_batch"]))
        self.reserve_bps = min(90, int(caps["max_order_bps_of_real_reserve"]))
        self.capital = int(greeting["capital"]["lamports"])
        self.cash = self.capital
        self.peak_equity = self.capital
        self.exposure_limit = min(1_200_000_000, self.capital * 12 // 100)
        self.cash_floor = self.capital * 85 // 100
        self.universe = {}
        self.campaigns = {}
        self.confirmations = {}
        self.pending = {}
        self.adjusted = {}
        self.holdings = {}
        self.qualified = set()
        self.stats = Counter()
        self.coverage_result = 0
        self.halted = False
        self.serial = 0
        self.start_slot = None
        self.time_origin = None
        self.observed_time = None
        self.clock_from_blocks = False
        self.elapsed = 0
        self.slot = 0

    def rates(self, coin):
        if coin is None:
            return self.defaults
        return (max(self.defaults[0], coin.fee_pair[0]),
                max(self.defaults[1], coin.fee_pair[1]))

    def decision_state(self, mint):
        coin = self.universe.get(mint)
        marked = self.adjusted.get(mint)
        if marked and (coin is None or marked[0] >= coin.last):
            return marked[1]
        return coin.curve if coin else (0, 0, 0, 0)

    def advance_clock(self, events):
        times = [int(e["block_time"]) for e in events if e.get("block_time") is not None]
        if self.start_slot is None and events:
            self.start_slot = self.slot
            self.clock_from_blocks = bool(times)
            if times:
                self.time_origin = min(times)
                self.observed_time = self.time_origin
        if self.clock_from_blocks:
            if times:
                self.observed_time = max(self.observed_time, max(times))
            self.elapsed = max(self.elapsed, self.observed_time - self.time_origin)
        elif self.start_slot is not None:
            self.elapsed = max(self.elapsed, (self.slot - self.start_slot) * 2 // 5)

    def absorb(self, batch):
        self.slot = int(batch["slot"])
        events = batch.get("events", [])
        self.advance_clock(events)
        touched = set()
        for event in events:
            mint, kind = event.get("mint"), event.get("event")
            if kind == "CreateEvent" and mint not in self.universe:
                allowed = (event.get("quote_mint") == NATIVE
                           and not event.get("is_mayhem_mode", False)
                           and not event.get("is_cashback_enabled", False))
                if allowed:
                    self.universe[mint] = Coin(event)
            coin = self.universe.get(mint)
            if coin is None:
                continue
            if kind == "TradeEvent":
                coin.observe(event)
                touched.add(mint)
            elif kind == "CompleteEvent":
                coin.complete = True
                self.confirmations.pop(mint, None)
        # Raw prints remain causal features; self-impact marks are a separate book.
        for marked in batch.get("marks", []):
            self.adjusted[marked["mint"]] = (int(marked["slot"]), reserves(marked))
        account = batch["account"]
        self.cash = int(account["cash_lamports"])
        self.holdings = {p["mint"]: (int(p["token_amount"]), int(p["cost_lamports"]))
                         for p in account.get("positions", []) if int(p["token_amount"]) > 0}
        for fill in batch.get("fills", []):
            identifier, mint = fill["client_id"], fill["mint"]
            self.pending.pop(identifier, None)
            book = self.campaigns.get(mint)
            if book is None:
                continue
            if book.awaiting == identifier:
                book.awaiting = ""
            status, side = fill["status"], fill["side"]
            quote, network = int(fill["quote_lamports"]), int(fill["tx_fee_lamports"])
            book.network_paid += network
            self.stats["ack_" + status] += 1
            if side == "buy":
                book.outlay += network
                if book.lane == "breadth":
                    self.coverage_result -= network
                if status == "filled":
                    book.outlay += quote
                    book.buy_quote += quote
                    if book.open_slot < 0:
                        book.open_slot = int(fill["slot"])
                        self.stats["opened_" + book.lane] += 1
                else:
                    book.next_try = self.slot + 60
            else:
                book.receipts -= network
                if book.lane == "breadth":
                    self.coverage_result -= network
                if status == "filled":
                    book.receipts += quote
                    book.sell_errors = 0
                    book.next_try = self.slot + 2
                else:
                    book.sell_errors += 1
                    book.next_try = self.slot + (16 if book.sell_errors >= 4 else 3)
        for mint, book in self.campaigns.items():
            if (book.buy_quote and not book.finished and mint not in self.holdings
                    and not book.awaiting):
                book.finished = True
                if book.buy_quote >= QUALIFY:
                    self.qualified.add(mint)
                if book.lane == "breadth":
                    # Network charges were debited at acknowledgment, including failures.
                    self.coverage_result += book.receipts - book.outlay + book.network_paid
                self.stats["closed_" + book.lane] += 1
        return touched

    def breadth_due(self):
        if self.elapsed < 1800:
            return 0
        return min(26, 4 + (self.elapsed - 1800) * 22 // 12600)

    def occupied(self):
        return set(self.holdings) | {row[0] for row in self.pending.values() if row[1] == "buy"}

    def reserved_mints(self):
        reserved = set()
        for mint in self.occupied():
            book = self.campaigns.get(mint)
            if book and not book.finished and book.buy_quote >= QUALIFY:
                reserved.add(mint)
            elif book and book.awaiting:
                row = self.pending.get(book.awaiting)
                if row and row[1] == "buy" and row[2] >= QUALIFY:
                    reserved.add(mint)
        return reserved - self.qualified

    def confirm_primary(self, mint, signal):
        """Spend nothing until a signal survives another observed wave of buyers."""
        coin = self.universe[mint]
        current = marginal(coin.curve)
        prior = self.confirmations.get(mint)
        lane = signal[0]
        if prior is None or prior[0] != lane or self.slot - prior[1] > 18:
            self.confirmations[mint] = (lane, self.slot, current)
            return False
        _, at, price = prior
        if current * BP < price * 9800 or current * BP > price * 10300:
            self.confirmations.pop(mint, None)
            return False
        wave = coin.demand(at)
        return (self.slot - at >= 2 and wave[2] >= 2 and wave[3] >= 2
                and wave[0] - wave[1] >= 100_000_000)

    def market_ok(self, coin, reserve_floor, age_floor, age_ceiling):
        age = self.slot - coin.birthday
        return (not coin.complete and age_floor <= age <= age_ceiling
                and reserve_floor <= coin.curve[2] <= 100 * SOL
                and min(coin.curve) > 0 and coin.last == self.slot and coin.last_side
                and self.slot - coin.founder_sale > 64 and self.slot - coin.drain > 16)

    def primary_signal(self, coin):
        if not self.market_ok(coin, 16 * SOL, 32, 7200):
            return None
        current = marginal(coin.curve)
        if coin.first_price <= 0 or current < coin.first_price * 18 // 10:
            return None
        buying, selling, buyers, slots, largest = coin.demand(self.slot - 24)
        if (buyers < 3 or slots < 2 or buying - selling < max(250_000_000, coin.curve[2] * 75 // BP)
                or buying * 100 < (buying + selling) * 65 or largest * 100 > buying * 55):
            return None
        window = [(at, value) for at, value in coin.prices if at >= self.slot - 240]
        if not window:
            return None
        high_index = max(range(len(window)), key=lambda i: (window[i][1], -window[i][0]))
        high_slot, high = window[high_index]
        if high < coin.first_price * 2:
            return None
        after_high = window[high_index + 1:]
        if after_high and 4 <= self.slot - high_slot <= 120:
            trough_slot, trough = min(after_high, key=lambda pair: (pair[1], pair[0]))
            demand = coin.demand(trough_slot)
            if (self.slot - trough_slot <= 24 and current * BP <= high * 9500
                    and current * BP >= high * 8400 and trough > 0
                    and trough * 10150 <= current * BP <= trough * 10550
                    and demand[2] >= 3 and demand[3] >= 2 and demand[0] - demand[1] >= 200_000_000):
                return ("pullback", buyers, (buying - selling) * BP // coin.curve[2])
        long_buy, long_sell, crowd, spread, dominant = coin.demand(self.slot - 72)
        anchor, recent = coin.anchor(self.slot - 48), coin.anchor(self.slot - 8)
        if (coin.curve[2] >= 30 * SOL and coin.progress() >= 5500 and crowd >= 9
                and spread >= 6 and buyers >= 4 and slots >= 3
                and buying - selling >= max(450_000_000, coin.curve[2] // 100)
                and long_buy * 100 >= (long_buy + long_sell) * 70
                and dominant * 100 <= long_buy * 35 and anchor > 0 and recent > 0
                and anchor * 10400 <= current * BP <= anchor * 11600
                and current * BP >= high * 9800 and current * BP <= recent * 10650):
            return ("graduation", crowd, (long_buy - long_sell) * BP // coin.curve[2])
        return None

    def breadth_signal(self, coin):
        stage = 2 if self.elapsed >= 14400 else (1 if self.elapsed >= 7200 else 0)
        floors = (4 * SOL, 2_500_000_000, 1_500_000_000)
        if not self.market_ok(coin, floors[stage], (32, 16, 8)[stage], 21600):
            return False
        buying, selling, buyers, slots, dominant = coin.demand(self.slot - 48)
        if (buyers < (4, 3, 2)[stage] or slots < (3, 2, 2)[stage]
                or buying - selling < (150_000_000, 80_000_000, 40_000_000)[stage]
                or buying * 100 < (buying + selling) * (65, 60, 55)[stage]
                or dominant * 100 > buying * (45, 60, 75)[stage]):
            return False
        anchor, current = coin.anchor(self.slot - 24), marginal(coin.curve)
        return (anchor > 0 and anchor * (10000, 9800, 9600)[stage] <= current * BP
                <= anchor * (11000, 11200, 11500)[stage])

    def emit(self, mint, side, quantity, reason, slippage):
        self.serial += 1
        identifier = "sprint-" + str(self.serial)
        field = "quote_lamports" if side == "buy" else "token_amount"
        order = {"client_id": identifier, "side": side, "mint": mint,
                 field: str(quantity), "max_slippage_bps": slippage}
        self.pending[identifier] = (mint, side, quantity)
        book = self.campaigns[mint]
        book.awaiting = identifier
        if side == "buy":
            book.buy_attempts += 1
        self.stats["order_" + reason] += 1
        return order

    def allocate(self, mint, lane):
        reserved_cash = sum((row[2] if row[1] == "buy" else 0) + self.tx_cost
                            for row in self.pending.values())
        exposure = sum(cost for _, cost in self.holdings.values())
        exposure += sum(row[2] for row in self.pending.values() if row[1] == "buy")
        state = self.decision_state(mint)
        target, minimum = (18_000_000, 12_000_000) if lane == "breadth" else (320_000_000, 60_000_000)
        amount = min(target, state[2] * self.reserve_bps // BP, self.exposure_limit - exposure,
                     self.cash - reserved_cash - self.cash_floor - (len(self.occupied()) + 3) * self.tx_cost)
        if amount < minimum:
            return 0
        spend, liquidation = preview_entry(amount, state, self.rates(self.universe[mint]), self.tx_cost)
        friction_limit = 500 if lane == "breadth" else 400
        if (spend < minimum or spend > amount
                or (spend + self.tx_cost - liquidation) * BP > spend * friction_limit):
            return 0
        return amount

    def close_amount(self, mint, held):
        quote, tokens, liquid, _ = self.decision_state(mint)
        limit = liquid * 98 // 100
        if min(quote, tokens, limit) <= 0 or held * quote // (tokens + held) <= limit:
            return held
        return max(1, min(held, limit * tokens // max(1, quote - limit)))

    def act(self, batch):
        touched = self.absorb(batch)
        values = {mint: cash_out(tokens, self.decision_state(mint),
                                  self.rates(self.universe.get(mint)), self.tx_cost)
                  for mint, (tokens, _) in self.holdings.items()}
        equity = self.cash + sum(values.values())
        self.peak_equity = max(self.peak_equity, equity)
        drawdown = (self.peak_equity - equity) * BP // max(1, self.peak_equity)
        if drawdown >= 1200 or equity * 100 <= self.capital * 88:
            self.halted = True
        orders = []
        for mint in sorted(self.holdings):
            book, coin = self.campaigns.get(mint), self.universe.get(mint)
            if book is None or coin is None:
                continue
            tokens = self.holdings[mint][0]
            unit = values[mint] * PRECISION // tokens
            book.peak_unit = max(book.peak_unit, unit)
            gain = (book.receipts + values[mint] - book.outlay) * BP // max(1, book.outlay)
            if gain >= 1400 and book.lane != "breadth":
                book.trail_armed = True
            age = self.slot - book.open_slot
            reason = ""
            if self.halted:
                reason = "portfolio"
            elif gain <= (-600 if book.lane == "breadth" else -900):
                reason = "loss"
            elif coin.founder_sale >= book.open_slot or self.slot - coin.drain <= 8:
                reason = "supply"
            elif gain >= (1000 if book.lane == "breadth" else 3200):
                reason = "take"
            elif book.trail_armed and unit * BP <= book.peak_unit * 9100:
                reason = "trail"
            elif self.slot - coin.last >= (16 if book.lane == "breadth" else 64):
                reason = "stale"
            elif book.lane == "breadth" and age >= (8 if self.elapsed >= 14400 else 12):
                reason = "breadth-time"
            elif book.lane != "breadth" and (age >= 300 or age >= 60 and gain < 500):
                reason = "timeout"
            if reason:
                book.exit_reason = reason
            if (book.exit_reason and not coin.complete and not book.awaiting
                    and self.slot >= book.next_try and len(orders) < self.order_limit):
                urgent = book.exit_reason in ("portfolio", "loss", "supply")
                slip = min(7000, (3000 if urgent else 1500) + 1000 * book.sell_errors)
                orders.append(self.emit(mint, "sell", self.close_amount(mint, tokens),
                                        book.exit_reason, slip))
        if self.halted or drawdown >= 800 or len(orders) >= self.order_limit:
            return orders
        occupied = self.occupied()
        potential = len(self.qualified) + len(self.reserved_mints())
        behind = potential < self.breadth_due()
        opened = sum(1 for book in self.campaigns.values() if book.buy_quote > 0)
        if len(occupied) >= self.position_limit or opened >= 40 or self.serial >= 160:
            return orders
        candidates, breadth = [], []
        for mint in sorted(touched - occupied):
            coin, old = self.universe[mint], self.campaigns.get(mint)
            if old and (old.buy_quote or old.buy_attempts >= 2 or self.slot < old.next_try):
                continue
            signal = self.primary_signal(coin)
            if signal and self.confirm_primary(mint, signal):
                lane, buyers, strength = signal
                candidates.append((-buyers, -strength, mint, lane))
            elif not signal and behind and mint not in self.qualified and self.breadth_signal(coin):
                flow = coin.demand(self.slot - 48)
                breadth.append((-flow[2], -(flow[0] - flow[1]), mint, "breadth"))
            if signal is None:
                self.confirmations.pop(mint, None)
        primary_room = self.position_limit - (1 if behind and self.position_limit > 1 else 0)
        choices = sorted(candidates) if len(occupied) < primary_room else []
        coverage_open = any(self.campaigns[m].lane == "breadth" for m in occupied if m in self.campaigns)
        coverage_mark = sum(min(0, self.campaigns[m].receipts + values.get(m, 0)
                                - self.campaigns[m].outlay + self.campaigns[m].network_paid)
                            for m in occupied if m in self.campaigns and self.campaigns[m].lane == "breadth"
                            and self.campaigns[m].buy_quote)
        if behind and not coverage_open and self.coverage_result + coverage_mark > -75_000_000:
            choices.extend(sorted(breadth))
        for _, _, mint, lane in choices:
            previous = self.campaigns.get(mint)
            if previous and previous.lane != lane:
                continue
            amount = self.allocate(mint, lane)
            if amount:
                if previous is None:
                    self.campaigns[mint] = Campaign(lane)
                self.confirmations.pop(mint, None)
                orders.append(self.emit(mint, "buy", amount, "open-" + lane, 350))
                break
        return orders


def run_stream():
    strategy = None
    for line in sys.stdin.buffer:
        incoming = json.loads(line)
        category = incoming.get("type")
        if category == "hello":
            if strategy is not None:
                raise ValueError("Duplicate hello")
            strategy = Sprint(incoming)
        elif category == "batch":
            if strategy is None:
                raise ValueError("Batch before hello")
            response = {"type": "reply", "seq": incoming["seq"], "orders": strategy.act(incoming)}
            sys.stdout.write(json.dumps(response, separators=(",", ":"), ensure_ascii=True) + "\n")
            sys.stdout.flush()
        elif category == "done":
            return
        else:
            raise ValueError("Unexpected replay message")
    raise EOFError("Stream ended before done")


if __name__ == "__main__":
    run_stream()
