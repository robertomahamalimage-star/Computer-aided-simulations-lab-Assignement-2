"""Discrete-event mall model. Times are minutes since opening at 09:00."""

import heapq
import math
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from itertools import count
from random import Random


SHOP_CLOSE = 12 * 60      # 21:00
FOOD_CLOSE = 13 * 60      # 22:00
OBSERVATION = 14 * 60     # 23:00
HOURLY_RATES = (20, 30, 40, 35, 60, 90, 105, 75, 45, 55, 80, 60)
ARRIVAL_PERIODS = (
    *((60 * i, 60 * (i + 1), rate) for i, rate in enumerate(HOURLY_RATES)),
    (SHOP_CLOSE, 765, 30), (765, FOOD_CLOSE, 12),
)
STORES = ("retail", "shop_a", "shop_b")
TABLES = ("small_tables", "large_tables")
AREAS = ("parking", *STORES, "order", *TABLES, "gate")
# Minutes, in (minimum, mode, maximum) order. Store activity is browsing.
ACTIVITY = {
    "retail": (15, 25, 45),
    "shop_a": (10, 18, 32),
    "shop_b": (10, 18, 32),
    "order": (2, 4, 7),
    "gate": (0.4, 0.8, 1.8),
}
CHECKOUT = {"retail": (1, 3, 6), "shop_a": (1, 2, 4), "shop_b": (1, 2, 4)}


@dataclass(frozen=True)
class Capacities:
    """Store fields specify staffed tills. Browsing space is unlimited."""
    parking: int = 72
    outside: int = 12
    retail: int = 3
    shop_a: int = 1
    shop_b: int = 1
    order: int = 4
    small_tables: int = 12
    large_tables: int = 8
    gate: int = 2

    def __post_init__(self):
        for area in (*AREAS, "outside"):
            capacity = getattr(self, area)
            minimum = 0 if area == "outside" else 1
            if type(capacity) is not int or capacity < minimum:
                raise ValueError(f"{area} capacity must be an integer of at least {minimum}")


@dataclass(frozen=True)
class Stop:
    area: str
    walk: float
    service: float
    checkout: float = 0.0

    def __post_init__(self):
        if self.area not in ACTIVITY:
            raise ValueError(f"unknown activity {self.area}")
        if not all(math.isfinite(t) and t >= 0 for t in (self.walk, self.service, self.checkout)):
            raise ValueError("durations must be finite and nonnegative")


@dataclass(frozen=True)
class Choices:
    """Uniform draws for routing at parking, after store one, and after store two."""
    entry: float
    first: float
    second: float

    def __post_init__(self):
        if not all(0 <= u < 1 for u in (self.entry, self.first, self.second)):
            raise ValueError("routing draws must be in [0, 1)")


@dataclass(frozen=True)
class Visit:
    """Immutable potential stops shared across scenarios, or a fixed path for validation."""
    arrival: float
    stops: tuple[Stop, ...]
    meal: float = 0.0
    size: int = 1
    choices: Choices | None = None

    def __post_init__(self):
        if not all(math.isfinite(t) and t >= 0 for t in (self.arrival, self.meal)):
            raise ValueError("arrival and meal duration must be finite and nonnegative")
        if type(self.size) is not int or not 1 <= self.size <= 5:
            raise ValueError("group size must be an integer from 1 to 5")
        if not self.stops or self.stops[-1].area != "gate" or any(s.area == "gate" for s in self.stops[:-1]):
            raise ValueError("every visit must end in a single payment gate stop")
        if self.choices is not None:
            areas = tuple(s.area for s in self.stops)
            if areas[-2:] != ("order", "gate") or areas[:-2] not in (
                ("retail",), ("shop_a",), ("shop_b",), ("shop_a", "shop_b"), ("shop_b", "shop_a")
            ):
                raise ValueError("dynamic routing needs potential shopping, ordering and gate stops")


def _triangular(rng: Random, low: float, mode: float, high: float) -> float:
    return rng.triangular(low, high, mode)


def _itinerary(arrival: float, rng: Random) -> Visit:
    # Preserve the former 40:35 retail/gallery mix conditional on choosing shopping.
    if rng.random() < 40 / 75:
        shops = ["retail"]
    else:
        shops = ["shop_a", "shop_b"]
        rng.shuffle(shops)
        if rng.random() >= 0.65:
            shops = shops[:1]
    stops = []
    for area in (*shops, "order", "gate"):
        walk = _triangular(rng, 1, 2, 5)
        activity = _triangular(rng, *ACTIVITY[area])
        till = _triangular(rng, *CHECKOUT[area]) if area in STORES else 0
        stops.append(Stop(area, walk, activity, till))
    return Visit(arrival, tuple(stops), _triangular(rng, 14, 24, 37), rng.randint(1, 5),
                 Choices(rng.random(), rng.random(), rng.random()))


def generate_day(rng: Random, hourly_rates: Sequence[float] | None = None) -> list[Visit]:
    """Draw independent Poisson increments in each interval, including the 21:45 rate change."""
    periods = ARRIVAL_PERIODS
    if hourly_rates is not None:
        periods = tuple((60 * i, 60 * (i + 1), rate) for i, rate in enumerate(hourly_rates))
    arrivals = []
    for start, end, rate in periods:
        if not math.isfinite(rate) or rate < 0:
            raise ValueError("arrival rates must be finite and nonnegative")
        if rate == 0:
            continue
        if end > FOOD_CLOSE:
            raise ValueError("positive arrival rates after 22:00 are invalid")
        time = start + rng.expovariate(rate / 60)
        while time < end:
            arrivals.append(time)
            time += rng.expovariate(rate / 60)
    return [_itinerary(time, rng) for time in arrivals]


def _meal_probabilities(time: float) -> tuple[float, float, float]:
    """Direct dining, dining after one store, and dining after two stores."""
    if 240 <= time < 360 or 600 <= time < SHOP_CLOSE:
        return 0.40, 0.35, 0.60
    return 0.15, 0.10, 0.30


@dataclass
class _Group:
    plan: Visit
    step: int = 0
    waiting_since: float = 0.0
    purchases: int = 0
    ate: bool = False
    missed_stop: bool = False

    @property
    def stop(self) -> Stop:
        return self.plan.stops[self.step]

    @property
    def table_class(self) -> str:
        return "small_tables" if self.plan.size <= 3 else "large_tables"


@dataclass
class _Resource:
    capacity: int
    busy: int = 0
    queue: deque[_Group] = field(default_factory=deque)
    busy_minutes: float = 0.0
    full_minutes: float = 0.0
    starts: int = 0
    wait_minutes: float = 0.0

    def occupy(self, waited: float):
        self.busy += 1
        self.starts += 1
        self.wait_minutes += waited


Metrics = dict[str, float | None]
Event = Callable[[_Group], None]


def _per(total: float, count: int) -> float | None:
    return total / count if count else None


class _Mall:
    def __init__(self, capacities: Capacities, horizon: float):
        self.horizon = horizon
        self.outside_limit = capacities.outside
        self.areas = {name: _Resource(getattr(capacities, name)) for name in AREAS}
        self.now = 0.0
        self.serial = count()
        self.calendar: list[tuple[float, bool, int, Event, _Group]] = []
        self.arrivals = self.parking_losses = self.departures = self.full_on_arrival = 0
        self.closed_outside = self.closed_after_parking = 0
        self.store_attempts = dict.fromkeys(STORES, 0)
        self.store_refusals = dict.fromkeys(STORES, 0)
        self.food_refusals = self.food_only_refusals = self.blocked_orders = 0
        self.sojourn = self.blocked_counter_minutes = self.all_tables_full_minutes = 0.0

    def schedule(self, time: float, event: Event, group: _Group, *, arrival: bool = False):
        heapq.heappush(self.calendar, (time, arrival, next(self.serial), event, group))

    def advance(self, time: float):
        dt = min(time, self.horizon) - min(self.now, self.horizon)
        for resource in self.areas.values():
            if not 0 <= resource.busy <= resource.capacity:
                raise RuntimeError("resource occupancy outside capacity bounds")
            resource.busy_minutes += dt * resource.busy
            if resource.busy == resource.capacity:
                resource.full_minutes += dt
        small, large = (self.areas[name] for name in TABLES)
        blocked = len(small.queue) + len(large.queue)
        if blocked > self.areas["order"].busy:
            raise RuntimeError("each blocked group must hold a counter")
        self.blocked_counter_minutes += dt * blocked
        if small.busy == small.capacity and large.busy == large.capacity:
            self.all_tables_full_minutes += dt
        self.now = time

    def arrive(self, group: _Group):
        self.arrivals += 1
        lot = self.areas["parking"]
        if lot.busy < lot.capacity:
            self.park(group)
        else:
            self.full_on_arrival += 1
            if len(lot.queue) < self.outside_limit:
                lot.queue.append(group)
            else:
                self.parking_losses += 1

    def park(self, group: _Group):
        self.areas["parking"].occupy(self.now - group.plan.arrival)
        choices = group.plan.choices
        if choices is not None:
            direct, _, _ = _meal_probabilities(self.now)
            if self.now >= SHOP_CLOSE or choices.entry < direct:
                group.step = len(group.plan.stops) - 2
        self.walk(group)

    def walk(self, group: _Group):
        self.schedule(self.now + group.stop.walk, self.reach_stop, group)

    def reach_stop(self, group: _Group):
        area = group.stop.area
        if area in STORES:
            self.store_attempts[area] += 1
            if self.now >= SHOP_CLOSE:
                self.store_refusals[area] += 1
                group.missed_stop = True
                self.after_store(group, refused=True)
            else:
                # A group admitted to the sales floor is entitled to checkout even after 21:00.
                self.schedule(self.now + group.stop.service, self.join_service, group)
        elif area == "order" and self.now >= FOOD_CLOSE:
            self.food_refusals += 1
            if not (group.purchases or group.ate):
                self.food_only_refusals += 1
            group.missed_stop = True
            group.step = len(group.plan.stops) - 1
            self.walk(group)
        else:
            self.join_service(group)

    def join_service(self, group: _Group):
        resource = self.areas[group.stop.area]
        group.waiting_since = self.now
        if resource.busy < resource.capacity:
            self.start_service(group)
        else:
            resource.queue.append(group)

    def start_service(self, group: _Group):
        stop = group.stop
        self.areas[stop.area].occupy(self.now - group.waiting_since)
        duration = stop.checkout if stop.area in STORES else stop.service
        self.schedule(self.now + duration, self.finish_service, group)

    def release_server(self, area: str):
        resource = self.areas[area]
        resource.busy -= 1
        if resource.queue:
            self.start_service(resource.queue.popleft())

    def finish_service(self, group: _Group):
        area = group.stop.area
        if area == "order":
            tables = self.areas[group.table_class]
            group.waiting_since = self.now
            if tables.busy == tables.capacity:
                self.blocked_orders += 1
                tables.queue.append(group)
            else:
                self.seat(group)
        elif area == "gate":
            self.release_server(area)
            self.departures += 1
            self.sojourn += self.now - group.plan.arrival
            if group.missed_stop and not (group.purchases or group.ate):
                self.closed_after_parking += 1
            lot = self.areas["parking"]
            lot.busy -= 1
            if lot.queue:
                self.park(lot.queue.popleft())
        else:
            self.release_server(area)
            group.purchases += 1
            self.after_store(group)

    def after_store(self, group: _Group, *, refused: bool = False):
        choices = group.plan.choices
        if choices is None:
            group.step += 1
        else:
            order_step = len(group.plan.stops) - 2
            draw = choices.first if group.step == 0 else choices.second
            prob = _meal_probabilities(self.now)[group.purchases]
            if self.now < FOOD_CLOSE and draw < prob:
                group.step = order_step
            elif not refused and group.step + 1 < order_step and self.now < SHOP_CLOSE:
                group.step += 1
            else:
                group.step = order_step + 1
        self.walk(group)

    def seat(self, group: _Group):
        self.areas[group.table_class].occupy(self.now - group.waiting_since)
        self.release_server("order")
        self.schedule(self.now + group.plan.meal, self.finish_meal, group)

    def finish_meal(self, group: _Group):
        group.ate = True
        tables = self.areas[group.table_class]
        tables.busy -= 1
        if tables.queue:
            self.seat(tables.queue.popleft())
        group.step += 1
        self.walk(group)

    def run(self, visits: Iterable[Visit]) -> Metrics:
        for plan in visits:
            if not 0 <= plan.arrival < min(self.horizon, FOOD_CLOSE):
                raise ValueError("arrivals must be in the observation window and before 22:00")
            self.schedule(plan.arrival, self.arrive, _Group(plan), arrival=True)
        while self.calendar:
            time, _, _, event, group = heapq.heappop(self.calendar)
            if self.now < FOOD_CLOSE <= time:
                # Close the exterior FIFO before a simultaneous stall release can admit anyone.
                self.advance(FOOD_CLOSE)
                exterior = self.areas["parking"].queue
                self.closed_outside = len(exterior)
                exterior.clear()
            self.advance(time)
            event(group)
        if self.arrivals != self.departures + self.parking_losses + self.closed_outside:
            raise RuntimeError("vehicle counts did not balance")
        if any(r.busy or r.queue for r in self.areas.values()):
            raise RuntimeError("the mall did not drain")
        for area in STORES:
            if self.store_attempts[area] != self.areas[area].starts + self.store_refusals[area]:
                raise RuntimeError(f"unaccounted store visit at {area}")
        if sum(self.areas[name].starts for name in TABLES) != self.areas["order"].starts:
            raise RuntimeError("a completed order did not get exactly one table")
        if self.departures != self.areas["parking"].starts or self.food_only_refusals > self.closed_after_parking:
            raise RuntimeError("inconsistent group outcomes")
        return self.metrics()

    def metrics(self) -> Metrics:
        lot, order, gate = (self.areas[a] for a in ("parking", "order", "gate"))
        small, large = (self.areas[a] for a in TABLES)
        closed = self.closed_outside + self.closed_after_parking
        result = {
            "arrivals": self.arrivals,
            "departures": self.departures,
            "completed": self.departures - self.closed_after_parking,
            "parking_losses": self.parking_losses,
            "closure_losses": closed,
            "dinner_closure_losses": self.closed_outside + self.food_only_refusals,
            "exterior_closure_losses": self.closed_outside,
            "parking_loss_pct": _per(100 * self.parking_losses, self.arrivals),
            "closure_loss_pct": _per(100 * closed, self.arrivals),
            "loss_pct": _per(100 * (self.parking_losses + closed), self.arrivals),
            "sojourn_min": _per(self.sojourn, self.departures),
            "outside_wait_min": _per(lot.wait_minutes, lot.starts),
            "order_wait_min": _per(order.wait_minutes, order.starts),
            "gate_wait_min": _per(gate.wait_minutes, gate.starts),
            "table_wait_min": _per(small.wait_minutes + large.wait_minutes, order.starts),
            "lot_full_on_arrival_pct": _per(100 * self.full_on_arrival, self.arrivals),
            "orders_blocked_pct": _per(100 * self.blocked_orders, order.starts),
            "food_refusals": self.food_refusals,
            "food_refusal_pct": _per(100 * self.food_refusals, order.starts + self.food_refusals),
            "counter_blocked_pct": 100 * self.blocked_counter_minutes / (self.horizon * order.capacity),
            "tables_full_pct": 100 * self.all_tables_full_minutes / self.horizon,
            "tables_util_pct": 100 * (small.busy_minutes + large.busy_minutes)
                               / (self.horizon * (small.capacity + large.capacity)),
        }
        for area in STORES:
            tills = self.areas[area]
            refused = self.store_refusals[area]
            result[f"{area}_wait_min"] = _per(tills.wait_minutes, tills.starts)
            result[f"{area}_refusals"] = refused
            result[f"{area}_refusal_pct"] = _per(100 * refused, self.store_attempts[area])
        for area in ("parking", "order", *TABLES):
            resource = self.areas[area]
            result[f"{area}_util_pct"] = 100 * resource.busy_minutes / (self.horizon * resource.capacity)
        for area in ("parking", *TABLES):
            resource = self.areas[area]
            result[f"{area}_full_pct"] = 100 * resource.full_minutes / self.horizon
        for area in TABLES:
            resource = self.areas[area]
            result[f"{area}_wait_min"] = _per(resource.wait_minutes, resource.starts)
        return result


def simulate(visits: Iterable[Visit], capacities: Capacities = Capacities(),
             horizon: float = OBSERVATION) -> Metrics:
    """Observe occupancy from 09:00, then drain the arrival cohort through its last exit."""
    if not math.isfinite(horizon) or horizon <= 0:
        raise ValueError("the observation window must be finite and positive")
    return _Mall(capacities, horizon).run(visits)
