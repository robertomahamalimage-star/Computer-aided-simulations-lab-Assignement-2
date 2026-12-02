# Lab 7 second report – Event scheduling and capacity in the mall simulator

A group that has collected its food still needs a table of the right size. In the baseline Saturday experiment, all tables were simultaneously occupied for 3.61% of the observation window. For 23.92% of finished orders, the group had to stay at its counter because every table of the required size was occupied. Adding four tables shortened the queue upstream.

## I. How the simulator works

The mall opens empty at 09:00. One group of one to five people arrives in one vehicle. Its members shop, order and pay together. The simulator samples group sizes uniformly and records one wait per group at each service. The baseline has 72 stalls, 12 exterior waiting places, three supermarket cashiers, one cashier in each of two gallery shops, four ordering counters, 12 small and eight large tables, and two parking payment gates. Store browsing has unlimited capacity.

| Data structure | Role in a simulated day |
| --- | --- |
| `Visit`, `Stop` and `Choices` | Immutable inputs give a group its size, arrival, potential stops, walks, shopping and payment durations, meal duration and uniform routing draws. Using the same inputs across scenarios pairs each day's demand. |
| `_Group` | The group's current stop, queue-entry time, completed purchases and meal outcome change as events execute. Its size identifies the only table class it can occupy. |
| `_Resource` | Each resource has an occupied count, a first-in, first-out queue and wait and occupancy totals. Each store queue is at its cashiers. A group's store-door arrival schedules browsing immediately if the door is open. The two table queues contain finished orders still occupying counters. |
| Future event set (FES) | A Python min-heap stores the event time, external-arrival flag, insertion sequence, handler and group. |

**Scheduling.** The FES starts with the vehicle arrivals. The scheduler removes the earliest event, accumulates occupancy for the elapsed interval and calls the event handler. A walk completion at a store schedules the end of browsing. At that time the group joins its checkout queue. Starting payment schedules completion. When the clock first crosses 22:00, the scheduler closes the exterior FIFO before processing any simultaneous stall release. Internal events have priority over new arrivals at the same timestamp, with insertion order breaking remaining ties. [Simulator implementation](lab6/model.py)

**Closing and routing.** The store cutoff is at the door. A group entering at 20:58 can pay after 21:00. A group reaching its second shop at 21:01 can lose that stop even though it has completed its first purchase. The dining decision uses the clock at parking or checkout completion. For example, a group that entered the supermarket at 12:40 and paid at 13:10 has a 35% chance of dining, compared with 10% if it had paid before 13:00. Direct dining probabilities are 40% during the 13:00–15:00 and 19:00–21:00 peaks and 15% otherwise while stores admit customers. After the second shop, the corresponding probabilities are 60% and 30%.

New arrivals from 21:00 come for dinner. Arrival intensity is 30 vehicles/hour until 21:45 and 12/hour from 21:45 until 22:00, giving an expected three vehicles in the final 15 minutes. The time at the **food queue** determines admission. A group arriving there at 21:59 can order after 22:00. A vehicle parked at 21:58 whose group walks for three minutes misses the queue and leaves via the gate. Every group still outside waiting for a stall at 22:00 leaves as a closing loss. External arrivals end at that instant. Occupancy measurements end at 23:00, and individual visits are followed through departure.

![Configured vehicle arrival rates from 09:00 to 23:00, with an enlarged view of the evening steps from 30 to 12 to zero vehicles per hour.](lab6/arrival-rates.png)

The arrival schedule peaks at 105 vehicles/hour from 15:00 to 16:00. Each step gives the Poisson rate used to generate arrivals during that interval.

**Compatible seating and counter blocking.** Groups of 1–3 require a small table and groups of 4–5 require a large table. In a hand-worked test, a large group finishes ordering at minute 3 and a small group at minute 4. A small table freed at minute 6 seats the waiting small group. The large group retains its counter until a large table becomes free at minute 11. Each seating event releases the corresponding counter and can start the next order immediately. [Regression tests](lab6/test_model.py)

## II. Scenario results and interpretation

The experiment replays 60 independently generated days under five configurations using seed 2026. Each alternative changes one type of capacity. Each estimate is a mean over days, and brackets give pointwise 95% intervals from 2,000 bootstrap resamples of days. Paired comparisons first take the difference within each day. Groups with immediate access contribute zero to wait averages. [Experiment code](lab6/__main__.py)

| Daily metric | Baseline | 108 parking stalls | 6 ordering counters | 24 tables (14 small, 10 large) | 2 checkouts per gallery shop |
| --- | ---: | ---: | ---: | ---: | ---: |
| Groups completing a visit/day | 695.67 [690.63, 700.85] | 719.12 [712.92, 725.37] | 700.48 [695.53, 705.55] | 704.50 [699.47, 709.63] | 698.65 [693.80, 703.88] |
| Total losses (% of arrivals) | 3.55 [2.94, 4.16] | 0.34 [0.24, 0.47] | 2.89 [2.36, 3.42] | 2.34 [1.88, 2.78] | 3.14 [2.55, 3.72] |
| Arrival to exit (min/parked group) | 52.44 [51.79, 53.10] | 53.02 [52.25, 53.82] | 50.96 [50.38, 51.55] | 49.82 [49.35, 50.26] | 50.65 [50.04, 51.30] |
| Queue before ordering (min/dining group) | 8.37 [7.39, 9.34] | 9.86 [8.67, 11.05] | 4.35 [3.62, 5.07] | 3.53 [3.03, 4.02] | 8.26 [7.29, 9.21] |
| Payment gate queue (min/parked group) | 0.21 [0.20, 0.23] | 0.28 [0.26, 0.31] | 0.23 [0.22, 0.24] | 0.24 [0.23, 0.25] | 0.25 [0.24, 0.26] |
| Small tables full (% of observation time) | 15.53 [14.40, 16.75] | 16.80 [15.58, 18.14] | 19.95 [18.45, 21.46] | 7.79 [7.00, 8.63] | 15.72 [14.62, 16.90] |
| Large tables full (% of observation time) | 19.28 [17.81, 20.73] | 20.95 [19.39, 22.53] | 22.73 [21.07, 24.43] | 7.97 [7.04, 8.87] | 19.30 [17.84, 20.79] |
| Shop A checkout queue (min/paying group) | 3.23 [2.89, 3.58] | 5.23 [4.55, 5.91] | 3.55 [3.16, 3.95] | 3.76 [3.37, 4.17] | 0.19 [0.17, 0.21] |
| Shop B checkout queue (min/paying group) | 3.43 [2.93, 3.96] | 5.02 [4.28, 5.78] | 3.58 [3.10, 4.10] | 3.78 [3.29, 4.31] | 0.19 [0.17, 0.21] |

**Baseline.** Checkout waits averaged 0.34 minutes at the supermarket, 3.23 at shop A and 3.43 at shop B. Groups of four or five held their ordering counter for an average of 1.26 minutes after preparation. Groups of one to three held it for 0.66 minutes. Closing prevented an average of 1.70 groups/day from completing any activity. Of those, 0.35/day [0.22, 0.48] parked but reached the food queue too late. In all five scenarios the exterior parking queue was empty at 22:00 on every simulated day. The baseline lost a further 24.27 groups/day when both the lot and the exterior queue were full.

**More parking.** Thirty-six additional stalls reduced total losses by 3.20 percentage points [2.65, 3.75]. More admitted groups reached shops and food counters. The queue before ordering grew by 1.50 minutes per dining group [1.09, 1.94], and the mean arrival-to-exit time increased by 0.59 minutes [0.34, 0.85].

**More counters.** Two additional counters shortened the pre-order queue by 4.01 minutes per dining group [3.69, 4.32]. A prepared group then spent 1.02 additional minutes holding a counter while waiting for a compatible table [0.94, 1.10]. This shifted some delay from the ordering queue to the space occupied by finished orders.

**More tables.** Adding two tables of each size reduced blocked counter time from 9.07% to 3.14% of installed counter-minutes. Mean arrival-to-exit time fell by 2.62 minutes [2.32, 2.93], the largest reduction of the four capacity changes.

![Percentage of completed orders waiting for a compatible table and percentage of counter time held by these groups in all five scenarios, with 95% confidence intervals.](lab6/food-court-blocking.png)

With six ordering counters, 34.36% of completed orders had to wait for a compatible table, compared with 23.92% at baseline and 11.67% with four extra tables. The right panel shows how much counter time those waits consumed during the 09:00–23:00 observation window.

**More gallery checkouts.** Staffing two checkouts at each gallery shop and three at the supermarket brought the mean checkout wait to about 11 seconds per paying group in both A and B. Across all parked groups, the mean visit shortened by 1.79 minutes [1.53, 2.06]. The pre-order queue changed by −0.11 minutes per dining group [−0.34, 0.11], an interval that includes zero.

The model uses illustrative demand and cashier durations. The intervals describe variation between simulated Saturdays under those assumptions. [Scenario KPIs and paired changes](lab6/results.md) · [Scenario comparison figure](lab6/scenario-comparison.png)

From the repository root, reproduce the estimates and run the mall validation tests with Python 3.10 or newer.

```sh
python3 -B -m lab6 --days 60 --seed 2026
python3 -B -m unittest -v lab6.test_model
```

With Matplotlib installed, add `--plot-dir lab6` to the experiment command to regenerate the figures.
