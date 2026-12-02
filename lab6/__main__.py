"""Run paired mall capacity scenarios and print a Markdown results table."""

import argparse
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from random import Random
from statistics import fmean, quantiles

from .model import STORES, Capacities, Metrics, generate_day, simulate


BASE = Capacities()
SCENARIOS = {
    "Baseline": BASE,
    "More parking": replace(BASE, parking=108),
    "More counters": replace(BASE, order=6),
    "More tables": replace(BASE, small_tables=14, large_tables=10),
    "More gallery checkouts": replace(BASE, shop_a=2, shop_b=2),
}
METRICS = {
    "arrivals": "Arriving groups/day",
    "departures": "Groups leaving through payment gates/day",
    "completed": "Groups completing a visit/day",
    "parking_losses": "Groups lost to full parking and exterior queue/day",
    "closure_losses": "Arrivals lost to closing without completing any activity/day",
    "dinner_closure_losses": "Of closing losses, groups missing dinner at 22:00/day",
    "exterior_closure_losses": "Of closing losses, groups still outside at 22:00/day",
    "parking_loss_pct": "Parking losses (% of arrivals)",
    "closure_loss_pct": "Closing losses (% of arrivals)",
    "loss_pct": "Total losses (% of arrivals)",
    "sojourn_min": "Arrival to exit (min/parked group)",
    "outside_wait_min": "Exterior wait (min/parked group)",
    "gate_wait_min": "Payment gate queue (min/parked group)",
    "order_wait_min": "Queue before ordering (min/dining group)",
    "table_wait_min": "Holding a counter for a table (min/dining group)",
    "small_tables_wait_min": "Holding a counter for a small table (min/group of 1–3)",
    "large_tables_wait_min": "Holding a counter for a large table (min/group of 4–5)",
    "parking_full_pct": "Parking full (% of observation time)",
    "lot_full_on_arrival_pct": "Find parking full (% of arrivals)",
    "tables_full_pct": "Both table classes full (% of observation time)",
    "small_tables_full_pct": "Small tables full (% of observation time)",
    "large_tables_full_pct": "Large tables full (% of observation time)",
    "orders_blocked_pct": "Find compatible tables full (% of completed orders)",
    "food_refusals": "Groups reaching a closed food queue/day",
    "food_refusal_pct": "Food queue refusals (% of attempts at the counter)",
    "counter_blocked_pct": "Blocked counters (% of installed counter-minutes)",
    "parking_util_pct": "Parking utilization (%)",
    "order_util_pct": "Counter utilization, including blocking (%)",
    "tables_util_pct": "Table utilization (%)",
    "small_tables_util_pct": "Small table utilization (%)",
    "large_tables_util_pct": "Large table utilization (%)",
}
for store, label in zip(STORES, ("Supermarket", "Shop A", "Shop B"), strict=True):
    METRICS[f"{store}_wait_min"] = f"{label} checkout queue (min/paying group)"
    METRICS[f"{store}_refusals"] = f"{label} visits refused at closing/day"
    METRICS[f"{store}_refusal_pct"] = f"{label} closing refusals (% of attempted entries)"

CONTRASTS = {
    "loss_pct": "Total losses (percentage points)",
    "sojourn_min": "Arrival to exit (min/parked group)",
    "order_wait_min": "Queue before ordering (min/dining group)",
    "table_wait_min": "Holding a counter for a table (min/dining group)",
    "counter_blocked_pct": "Blocked counter time (percentage points)",
    "shop_a_wait_min": METRICS["shop_a_wait_min"],
    "shop_b_wait_min": METRICS["shop_b_wait_min"],
}
BOOTSTRAPS = 2000


def run_scenarios(days: int, seed: int) -> dict[str, list[Metrics]]:
    if days < 1:
        raise ValueError("at least one day is required")
    day_seeds = Random(seed)
    results: dict[str, list[Metrics]] = {name: [] for name in SCENARIOS}
    for _ in range(days):
        plans = generate_day(Random(day_seeds.getrandbits(128)))
        for name, capacity in SCENARIOS.items():
            results[name].append(simulate(plans, capacity))
    return results


def reported_metrics(results: dict[str, list[Metrics]]) -> dict[str, str]:
    metrics = METRICS.copy()
    if all(day["exterior_closure_losses"] == 0 for days in results.values() for day in days):
        del metrics["exterior_closure_losses"]
    return metrics


@dataclass(frozen=True)
class Estimate:
    mean: float | None
    lower: float | None
    upper: float | None

    def display(self) -> str:
        if self.mean is None:
            return "undefined"
        if self.lower is None:
            return f"{self.mean:.2f} (CI unavailable)"
        return f"{self.mean:.2f} [{self.lower:.2f}, {self.upper:.2f}]"


def mean_ci(observations: Iterable[float | None]) -> Estimate:
    """Percentile bootstrap interval for the mean across independently generated days."""
    values = [x for x in observations if x is not None]
    if not values:
        return Estimate(None, None, None)
    mean = fmean(values)
    if len(values) < 2:
        return Estimate(mean, None, None)
    if min(values) == max(values):
        return Estimate(mean, mean, mean)
    # A fixed resampling seed makes reported bounds repeatable across runs.
    rng = Random(1983)
    boot = [fmean(rng.choices(values, k=len(values))) for _ in range(BOOTSTRAPS)]
    cutoffs = quantiles(boot, n=40, method="inclusive")
    return Estimate(mean, cutoffs[0], cutoffs[-1])


def paired_change(scenario: list[Metrics], baseline: list[Metrics], metric: str) -> Estimate:
    changes = []
    for day, base_day in zip(scenario, baseline, strict=True):
        value, reference = day[metric], base_day[metric]
        if value is not None and reference is not None:
            changes.append(value - reference)
    return mean_ci(changes)


def print_table(labels: Iterable[str], rows: Iterable[list[str]]):
    header = ["Metric", *labels]
    print("| " + " | ".join(header) + " |")
    print("| " + " | ".join("---" for _ in header) + " |")
    for row in rows:
        print("| " + " | ".join(row) + " |")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=60, help="independent simulated days per scenario")
    parser.add_argument("--seed", type=int, default=2026, help="master seed for visitor demand")
    plots = parser.add_mutually_exclusive_group()
    plots.add_argument("--plot", type=Path, help="also save a scenario comparison figure (requires Matplotlib)")
    plots.add_argument("--plot-dir", type=Path, metavar="DIR",
                       help="save all three report figures in DIR (requires Matplotlib)")
    args = parser.parse_args()
    if args.days < 2:
        parser.error("use at least two days to estimate confidence intervals")
    results = run_scenarios(args.days, args.seed)
    print("# Mall scenario results\n")
    print(f"{args.days} independent days per scenario, demand seed {args.seed}. "
          f"Cells show the mean [95% day-bootstrap interval] with {BOOTSTRAPS:,} resamples.\n")
    metrics = reported_metrics(results)
    estimates = {
        metric: {name: mean_ci(day[metric] for day in days) for name, days in results.items()}
        for metric in metrics
    }
    rows = [
        [label, *(estimate.display() for estimate in estimates[metric].values())]
        for metric, label in metrics.items()
    ]
    print_table(results, rows)

    print("\n## Paired change from baseline\n")
    print("Each change uses the same arriving groups and random draws in both configurations.\n")
    alternatives = [name for name in results if name != "Baseline"]
    rows = []
    for metric, label in CONTRASTS.items():
        cells = [paired_change(results[name], results["Baseline"], metric).display() for name in alternatives]
        rows.append([label, *cells])
    print_table(alternatives, rows)

    if args.plot or args.plot_dir:
        from .plot import plot_arrival_rates, plot_comparison, plot_food_court_blocking

        comparison_path = args.plot
        if args.plot_dir:
            args.plot_dir.mkdir(parents=True, exist_ok=True)
            plot_arrival_rates(args.plot_dir / "arrival-rates.png")
            plot_food_court_blocking(estimates, args.plot_dir / "food-court-blocking.png", args.days)
            comparison_path = args.plot_dir / "scenario-comparison.png"
        plot_comparison(estimates, comparison_path, args.days)


if __name__ == "__main__":
    main()
