import math
import unittest
from dataclasses import replace
from random import Random
from statistics import fmean, stdev

from .__main__ import METRICS, mean_ci, paired_change, reported_metrics, run_scenarios
from .model import (
    AREAS, ARRIVAL_PERIODS, FOOD_CLOSE, OBSERVATION, SHOP_CLOSE, STORES,
    Capacities, Choices, Stop, Visit, generate_day, simulate,
)


def visit(arrival, *services, meal=0, size=1):
    return Visit(arrival, tuple(Stop(area, 0, duration) for area, duration in services), meal, size)


class MallTests(unittest.TestCase):
    def test_blocked_counter_holds_up_next_order(self):
        visits = [visit(0, ("order", 1), ("gate", 1), meal=5) for _ in range(3)]
        result = simulate(visits, Capacities(parking=3, order=1, small_tables=1, gate=1), horizon=10)
        # Seats transfer at 1, 6, 11. Departures at 7, 12, 17 include the drain.
        self.assertEqual(result["departures"], 3)
        self.assertEqual(result["sojourn_min"], 12)
        self.assertAlmostEqual(result["order_wait_min"], 7 / 3)
        self.assertAlmostEqual(result["table_wait_min"], 8 / 3)
        self.assertAlmostEqual(result["orders_blocked_pct"], 200 / 3)
        # Only minutes 0 through 10 contribute to the time averages.
        self.assertEqual(result["counter_blocked_pct"], 70)
        self.assertEqual(result["order_util_pct"], 100)
        self.assertEqual(result["small_tables_full_pct"], 90)
        self.assertEqual(result["tables_full_pct"], 0)
        self.assertEqual(result["parking_full_pct"], 70)
        self.assertEqual(result["parking_util_pct"], 90)
        self.assertEqual(result["gate_wait_min"], 0)

    def test_finished_orders_get_tables_in_fifo_order(self):
        visits = [visit(0, ("order", prep), ("gate", 0), meal=meal)
                  for prep, meal in [(1, 9), (2, 1), (3, 10)]]
        result = simulate(visits, Capacities(order=3, small_tables=1), horizon=30)
        # Departure times are 10, 11 and 21. Serving the last blocked diner first changes the mean.
        self.assertEqual(result["sojourn_min"], 14)
        self.assertAlmostEqual(result["table_wait_min"], 16 / 3)

    def test_parking_fifo_loss_payment_and_drain(self):
        visits = [visit(t, ("gate", duration)) for t, duration in [(0, 5), (1, 1), (2, 1), (5, 1)]]
        metrics = simulate(visits, Capacities(parking=1, outside=1, gate=1), horizon=6)
        self.assertEqual(metrics["arrivals"], 4)
        self.assertEqual(metrics["departures"], 3)
        self.assertEqual(metrics["loss_pct"], 25)
        self.assertEqual(metrics["lot_full_on_arrival_pct"], 75)
        self.assertAlmostEqual(metrics["outside_wait_min"], 5 / 3)
        self.assertEqual(metrics["sojourn_min"], 4)
        self.assertEqual(metrics["parking_full_pct"], 100)

    def test_gate_release_precedes_a_simultaneous_arrival(self):
        visits = [visit(0, ("gate", 3)), visit(3, ("gate", 1))]
        metrics = simulate(visits, Capacities(parking=1, outside=0), horizon=5)
        self.assertEqual(metrics["loss_pct"], 0)
        self.assertEqual(metrics["parking_util_pct"], 80)

    def test_uncongested_visits_equal_sum_of_planned_durations(self):
        plans = [replace(p, choices=None) for p in generate_day(Random(42), (30, 70))]
        capacity = Capacities(**{name: len(plans) + 1 for name in AREAS})
        metrics = simulate(plans, capacity, horizon=120)
        expected = fmean(p.meal + sum(s.walk + s.service + s.checkout for s in p.stops) for p in plans)
        self.assertAlmostEqual(metrics["sojourn_min"], expected)
        self.assertEqual(metrics["departures"], len(plans))
        for metric in ("loss_pct", "outside_wait_min", "order_wait_min", "table_wait_min"):
            self.assertEqual(metrics[metric], 0)

    def test_empty_day_and_invalid_inputs(self):
        result = simulate(generate_day(Random(4), (0,)))
        self.assertEqual(result["arrivals"], 0)
        self.assertIsNone(result["sojourn_min"])
        self.assertIsNone(result["loss_pct"])
        self.assertEqual(result["parking_full_pct"], 0)
        with self.assertRaises(ValueError):
            Capacities(small_tables=0)
        with self.assertRaises(ValueError):
            simulate([visit(60, ("gate", 1))], horizon=60)
        with self.assertRaises(ValueError):
            visit(0, ("gate", 1), size=6)

    def test_hourly_arrival_counts_against_poisson_expectations(self):
        rates = (0, 4, 20, 0)
        totals = [0] * len(rates)
        rng = Random(83)
        for _ in range(300):
            for plan in generate_day(rng, rates):
                totals[int(plan.arrival // 60)] += 1
        for rate, observed in zip(rates, totals):
            expected = rate * 300
            self.assertLessEqual(abs(observed - expected), 5 * math.sqrt(expected))

    def test_single_stall_against_transient_two_state_ctmc(self):
        # M/M/1/1 loss system, initially empty. A customer goes directly to payment.
        capacity = Capacities(parking=1, outside=0, gate=1)
        arrival_rate, payment_rate, horizon = 0.4, 0.6, 60
        rng = Random(129)
        full_fractions = []
        for _ in range(240):
            visits = []
            time = rng.expovariate(arrival_rate)
            while time < horizon:
                visits.append(visit(time, ("gate", rng.expovariate(payment_rate))))
                time += rng.expovariate(arrival_rate)
            full_fractions.append(simulate(visits, capacity, horizon)["parking_full_pct"] / 100)
        rate = arrival_rate + payment_rate
        expected = arrival_rate / rate * (1 - (1 - math.exp(-rate * horizon)) / (rate * horizon))
        standard_error = stdev(full_fractions) / math.sqrt(len(full_fractions))
        self.assertAlmostEqual(fmean(full_fractions), expected, delta=5 * standard_error)

    def test_scenarios_share_demand_and_record_every_metric(self):
        results = run_scenarios(2, 27)
        for scenario in results.values():
            for day, baseline in zip(scenario, results["Baseline"], strict=True):
                self.assertEqual(day["arrivals"], baseline["arrivals"])
                self.assertEqual(set(day), set(METRICS))
                self.assertLessEqual(day["counter_blocked_pct"], day["order_util_pct"])
                self.assertEqual(day["arrivals"], day["completed"] + day["parking_losses"] + day["closure_losses"])

    def test_exterior_closing_losses_shown_if_observed_on_any_day(self):
        metric = "exterior_closure_losses"
        all_metrics = set(METRICS)
        results = {
            "Baseline": [{metric: 0}, {metric: 0}],
            "More parking": [{metric: 0}, {metric: 0}],
        }
        self.assertEqual(set(reported_metrics(results)), all_metrics - {metric})
        results["More parking"][1][metric] = 1
        self.assertEqual(set(reported_metrics(results)), all_metrics)

    def test_checkouts_are_independent_and_browsing_overlaps(self):
        # Both groups in each store finish browsing together, even with one till.
        gate = Stop("gate", 0, 0)
        durations = (6, 2, 4)
        plans = [Visit(0, (Stop(area, 0, 3, duration), gate), size=size)
                 for area, duration in zip(STORES, durations) for size in (1, 5)]
        result = simulate(plans, Capacities(retail=1))
        for area, duration in zip(STORES, durations):
            self.assertEqual(result[f"{area}_wait_min"], duration / 2)
            self.assertNotIn(f"{area}_util_pct", result)

    def test_payment_gate_wait_is_per_group_and_excludes_payment(self):
        result = simulate([visit(0, ("gate", 6), size=5), visit(0, ("gate", 1))], Capacities(gate=1))
        self.assertEqual(result["gate_wait_min"], 3)
        self.assertNotIn("gate_util_pct", result)

    def test_store_cutoff_is_at_entrance_and_honours_late_checkout(self):
        gate = Stop("gate", 0, 0)
        for area in STORES:
            with self.subTest(area=area):
                plans = [
                    Visit(718, (Stop(area, 0, 4, 5), gate)),
                    Visit(719, (Stop(area, 0, 4, 1), gate)),
                    Visit(719, (Stop(area, 1, 1, 1), gate)),
                ]
                result = simulate(plans, Capacities(retail=1))
                self.assertEqual(result["completed"], 2)
                self.assertEqual(result["departures"], 3)
                self.assertEqual(result["closure_losses"], 1)
                self.assertEqual(result["dinner_closure_losses"], 0)
                self.assertEqual(result[f"{area}_refusals"], 1)
                self.assertAlmostEqual(result[f"{area}_refusal_pct"], 100 / 3)
                self.assertEqual(result[f"{area}_wait_min"], 2)

    def test_second_shop_refusal_is_a_lost_stop_in_a_completed_visit(self):
        stops = (Stop("shop_a", 0, 0, 0.5), Stop("shop_b", 1, 1, 1), Stop("order", 0, 1), Stop("gate", 0, 0))
        result = simulate([Visit(719, stops, choices=Choices(0.9, 0.9, 0.9))])
        self.assertEqual(result["shop_b_refusals"], 1)
        self.assertEqual(result["closure_losses"], 0)
        self.assertEqual(result["completed"], 1)

    def test_shop_customer_can_dine_after_21_or_miss_only_the_meal_at_22(self):
        for browsing, misses_food in [(3, False), (60, True)]:
            with self.subTest(browsing=browsing):
                stops = (Stop("retail", 0, browsing, 0.5), Stop("order", 1, 1), Stop("gate", 0, 0))
                plan = Visit(719, stops, meal=1, size=5, choices=Choices(0.9, 0.05, 0.9))
                result = simulate([plan])
                self.assertEqual(result["food_refusals"], int(misses_food))
                self.assertEqual(result["large_tables_wait_min"] is None, misses_food)
                self.assertEqual(result["completed"], 1)
                self.assertEqual(result["dinner_closure_losses"], 0)
                self.assertEqual(result["closure_losses"], 0)

    def test_food_queue_cutoff_uses_arrival_at_counter_and_preserves_fifo(self):
        gate = Stop("gate", 0, 0)
        plans = [
            Visit(778, (Stop("order", 0, 4), gate), meal=2),
            Visit(779, (Stop("order", 0.5, 1), gate), meal=1),
            Visit(779, (Stop("order", 1, 1), gate)),
            Visit(779, (Stop("order", 2, 1), gate)),
        ]
        result = simulate(plans, Capacities(order=1))
        self.assertEqual(result["food_refusals"], 2)
        self.assertEqual(result["dinner_closure_losses"], 2)
        self.assertEqual(result["closure_losses"], 2)
        self.assertEqual(result["completed"], 2)
        self.assertEqual(result["order_wait_min"], 1.25)
        self.assertEqual(result["food_refusal_pct"], 50)
        with self.assertRaises(ValueError):
            simulate([visit(FOOD_CLOSE, ("order", 1), ("gate", 1))])

    def test_exterior_fifo_closes_before_simultaneous_stall_release(self):
        plans = [visit(775, ("gate", 5)), visit(777, ("order", 1), ("gate", 1)),
                 visit(778, ("order", 1), ("gate", 1))]
        result = simulate(plans, Capacities(parking=1, outside=1))
        self.assertEqual(result["parking_losses"], 1)
        self.assertEqual(result["dinner_closure_losses"], 1)
        self.assertEqual(result["exterior_closure_losses"], 1)
        self.assertEqual(result["food_refusals"], 0)
        self.assertEqual(result["departures"], 1)

    def test_compatible_table_transfer_can_bypass_an_older_incompatible_group(self):
        plans = [visit(0, ("order", prep), ("gate", 0), meal=meal, size=size)
                 for size, prep, meal in [(4, 1, 10), (1, 2, 4), (5, 3, 1), (3, 4, 1)]]
        result = simulate(plans, Capacities(small_tables=1, large_tables=1), horizon=20)
        # Small table transfers at minute 6, large at 11. Both pools are full only from 2 to 7.
        self.assertEqual(result["large_tables_wait_min"], 4)
        self.assertEqual(result["small_tables_wait_min"], 1)
        self.assertEqual(result["table_wait_min"], 2.5)
        self.assertEqual(result["tables_full_pct"], 25)
        self.assertEqual(result["counter_blocked_pct"], 12.5)

    def test_occupancy_stops_at_23_while_visits_drain(self):
        result = simulate([visit(779, ("order", 65), ("gate", 1), meal=5)], Capacities(order=1))
        self.assertEqual(result["sojourn_min"], 71)
        self.assertEqual(result["small_tables_util_pct"], 0)
        self.assertAlmostEqual(result["order_util_pct"], 100 * (OBSERVATION - 779) / OBSERVATION)

    def test_direct_dining_uses_actual_clock_and_all_evening_arrivals_dine(self):
        stops = (Stop("retail", 0, 0), Stop("order", 0, 0), Stop("gate", 0, 0))
        for time, dines in [(239, False), (240, True), (359, True), (360, False),
                            (599, False), (600, True), (SHOP_CLOSE, True), (779, True)]:
            with self.subTest(time=time):
                result = simulate([Visit(time, stops, choices=Choices(0.25, 0.9, 0.9))])
                self.assertEqual(result["order_wait_min"] is not None, dines)
                self.assertEqual(result["retail_wait_min"] is None, dines)

    def test_shopping_groups_decide_whether_to_dine_when_checkout_finishes(self):
        gate = Stop("gate", 0, 0)
        order = Stop("order", 0, 1)
        for shops in [(Stop("retail", 0, 3, 2),), (Stop("shop_a", 0, 1, 1), Stop("shop_b", 0, 1, 2))]:
            draws = Choices(0.9, 0.2 if len(shops) == 1 else 0.9, 0.45)
            for time, dines in [(235, True), (355, False), (595, True)]:
                with self.subTest(shops=len(shops), time=time):
                    result = simulate([Visit(time, (*shops, order, gate), choices=draws)])
                    self.assertEqual(result["order_wait_min"] is not None, dines)

    def test_evening_demand_and_group_sizes(self):
        self.assertEqual(ARRIVAL_PERIODS[-2:], ((SHOP_CLOSE, 765, 30), (765, FOOD_CLOSE, 12)))
        rng = Random(31)
        counts = [0, 0]
        sizes = set()
        for _ in range(40):
            for plan in generate_day(rng):
                sizes.add(plan.size)
                self.assertLess(plan.arrival, FOOD_CLOSE)
                if plan.arrival >= SHOP_CLOSE:
                    counts[plan.arrival >= 765] += 1
        self.assertEqual(sizes, {1, 2, 3, 4, 5})
        for observed, expected in zip(counts, (40 * 0.75 * 30, 40 * 0.25 * 12)):
            self.assertLessEqual(abs(observed - expected), 5 * math.sqrt(expected))

    def test_paired_intervals_resample_differences_by_day(self):
        baseline = [{"x": 10}, {"x": 100}, {"x": 1000}]
        alternative = [{"x": 14}, {"x": 104}, {"x": 1004}]
        estimate = paired_change(alternative, baseline, "x")
        self.assertEqual((estimate.lower, estimate.mean, estimate.upper), (4, 4, 4))
        self.assertIsNone(mean_ci([None, None]).mean)
        self.assertIsNone(mean_ci([None, 7]).lower)
