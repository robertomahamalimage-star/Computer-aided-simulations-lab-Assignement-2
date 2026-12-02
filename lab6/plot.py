"""Report figures for the mall arrival schedule and capacity experiments."""

from matplotlib.figure import Figure

from .model import ARRIVAL_PERIODS, FOOD_CLOSE, OBSERVATION, SHOP_CLOSE


def plot_comparison(estimates, path, days):
    panels = [
        ("sojourn_min", "Arrival to exit", "Minutes per parked group"),
        ("loss_pct", "Unserved groups", "Percent of arrivals"),
        ("order_wait_min", "Queue before ordering", "Minutes per dining group"),
    ]
    _plot_scenario_metrics(estimates, path, days, panels)


def plot_food_court_blocking(estimates, path, days):
    panels = [
        ("orders_blocked_pct", "Orders waiting for a suitable table", "Percent of completed orders"),
        ("counter_blocked_pct", "Counters held after food is ready", "Percent of installed counter-minutes"),
    ]
    _plot_scenario_metrics(estimates, path, days, panels, label_percentages=True)


def _plot_scenario_metrics(estimates, path, days, panels, *, label_percentages=False):
    fig = Figure(figsize=(10.8, 3.5))
    axes = fig.subplots(1, len(panels), sharey=True, sharex=label_percentages)
    names = list(estimates[panels[0][0]])
    for ax, (metric, title, unit) in zip(axes, panels):
        for row, name in enumerate(names):
            estimate = estimates[metric][name]
            if estimate.mean is None:
                continue
            color = "#354150" if name == "Baseline" else "#00746f"
            if estimate.lower is not None:
                ax.hlines(row, estimate.lower, estimate.upper, color=color, linewidth=2)
                ax.plot([estimate.lower, estimate.upper], [row, row], "|", color=color)
            ax.plot(estimate.mean, row, "o", color=color, markersize=6)
            if label_percentages:
                end = estimate.upper if estimate.upper is not None else estimate.mean
                ax.annotate(f"{estimate.mean:.1f}%", (end, row), xytext=(6, 0),
                            textcoords="offset points", va="center", fontsize=9, color=color)
        ax.set_title(title, fontsize=12, loc="left")
        ax.set_xlabel(unit, fontsize=10)
        ax.set_ylim(len(names) - 0.5, -0.5)
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#dbe1e3", linewidth=0.8)
        ax.tick_params(length=0, pad=5, labelsize=9)
        for spine in ax.spines.values():
            spine.set_visible(False)

    for ax in axes:
        if label_percentages:
            ax.margins(x=0.20)
        ax.set_xlim(left=0)
    axes[0].set_yticks(range(len(names)), names)
    fig.subplots_adjust(left=0.17, right=0.98, bottom=0.28, top=0.86, wspace=0.24)
    fig.text(0.17, 0.06, f"Mean daily values with 95% bootstrap intervals across {days} simulated Saturdays.",
             fontsize=9, color="#354150")
    fig.savefig(path, dpi=180, facecolor="white")


def plot_arrival_rates(path):
    periods = (*ARRIVAL_PERIODS, (FOOD_CLOSE, OBSERVATION, 0))
    evening = [period for period in periods if period[0] >= SHOP_CLOSE]
    fig = Figure(figsize=(10.8, 3.6), layout="constrained")
    overview, detail = fig.subplots(1, 2, width_ratios=(2, 1))
    panels = [
        (overview, periods, "Vehicle arrival schedule", range(0, OBSERVATION + 1, 120)),
        (detail, evening, "Evening detail", [start for start, _, _ in evening] + [OBSERVATION]),
    ]
    for ax, intervals, title, ticks in panels:
        edges = [start for start, _, _ in intervals] + [intervals[-1][1]]
        rates = [rate for _, _, rate in intervals]
        ax.stairs(rates, edges, fill=True, facecolor="#dcefed", edgecolor="none")
        ax.stairs(rates, edges, baseline=None, color="#00746f", linewidth=2.4)
        ax.set_xlim(edges[0], edges[-1])
        ax.set_ylim(0, max(1, max(rates)) * 1.22)
        ax.set_xticks(ticks, [f"{9 + t // 60:02d}:{t % 60:02d}" for t in ticks])
        ax.set_title(title, loc="left", fontsize=13)
        ax.set_xlabel("Time of day")
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dbe1e3", linewidth=0.8)
        ax.tick_params(length=0, pad=5, labelsize=9)
        for spine in ax.spines.values():
            spine.set_visible(False)

    overview.set_ylabel("Vehicles per hour")
    peak = max(ARRIVAL_PERIODS, key=lambda period: period[2])
    for ax, intervals in ((overview, [peak]), (detail, evening)):
        for start, end, rate in intervals:
            ax.annotate(f"{rate:g}/h", ((start + end) / 2, rate), xytext=(0, 7),
                        textcoords="offset points", ha="center", fontsize=10, color="#354150")
    fig.savefig(path, dpi=180, facecolor="white")
