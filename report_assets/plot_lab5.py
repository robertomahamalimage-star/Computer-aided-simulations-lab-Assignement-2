"""Reproduce the two Beta diagnostics in the joint laboratory report."""

from pathlib import Path
from random import Random

import numpy as np
from matplotlib.figure import Figure

from lab5 import _count_runs, beta22, beta22_goodness_of_fit, compound_poisson, lognormal


def main():
    n = 5000
    rng = Random(42)
    # Follow the same stream and generator order as the Lab 5 command.
    for _ in range(n):
        lognormal(0, 1, rng)
    for _ in range(n):
        compound_poisson(2, 3, rng)
    samples = [beta22(rng) for _ in range(n)]

    fig = Figure(figsize=(8.8, 2.75), layout="constrained")
    fit, runs = fig.subplots(1, 2)
    teal, ink = "#00746f", "#354150"
    distance, cutoff = beta22_goodness_of_fit(samples)
    x = np.repeat(np.sort(samples), 2)
    levels = np.column_stack((np.arange(n), np.arange(1, n + 1))).ravel() / n
    gap = levels - x**2 * (3 - 2 * x)
    fit.axhspan(-cutoff, cutoff, color="#e2f0ef")
    for bound in (-cutoff, cutoff):
        fit.axhline(bound, linestyle="--", linewidth=1, color=ink)
    fit.axhline(0, linewidth=0.7, color="#85909a")
    fit.plot(x, gap, color=teal, linewidth=1)
    farthest = np.argmax(abs(gap))
    fit.plot(x[farthest], gap[farthest], "o", markersize=4, color=ink)
    offset = 8 if gap[farthest] > 0 else -12
    fit.annotate(f"KS distance {distance:.5f}", (x[farthest], gap[farthest]),
                 xytext=(6, offset), textcoords="offset points", fontsize=8, color=ink)
    fit.set(xlabel="Beta sample value", ylabel="Empirical CDF minus target CDF",
            xlim=(0, 1), ylim=(-1.18 * cutoff, 1.18 * cutoff))
    fit.set_title("Marginal fit", loc="left")

    labels = [v >= 0.5 for v in samples]
    observed = _count_runs(labels)
    null_runs = []
    for _ in range(999):
        rng.shuffle(labels)
        null_runs.append(_count_runs(labels))
    runs.hist(null_runs, bins=22, color="#91c5be", edgecolor="white", linewidth=0.6)
    runs.axvline(observed, color=ink, linewidth=1.8, label=f"Observed {observed:,}")
    runs.legend(frameon=False, fontsize=8)
    runs.set(xlabel="Number of runs", ylabel="Permutations per bin")
    runs.set_title("Order of consecutive draws", loc="left")

    for ax in (fit, runs):
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=8)
    fig.savefig(Path(__file__).with_name("beta-validation.pdf"), metadata={"CreationDate": None})


if __name__ == "__main__":
    main()
