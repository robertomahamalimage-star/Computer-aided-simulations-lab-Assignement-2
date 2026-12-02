# Lab 7 second report – Event scheduling and capacity in the mall simulator

A group that has collected its food still needs a table of the right size. In the baseline Saturday experiment, all tables were simultaneously occupied for 3.53% of the observation window. Yet 24.07% of finished orders had to stay at a counter because their own table class was full. This distinction helps explain how adding four tables shortened the queue upstream.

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

New arrivals from 21:00 come for dinner. Arrival intensity is 30 vehicles/hour until 21:45 and 8/hour until 22:00. The time at the **food queue** determines admission. A group arriving there at 21:59 can order after 22:00. A vehicle parked at 21:58 whose group walks for three minutes misses the queue and leaves via the gate. Every group still outside waiting for a stall at 22:00 leaves as a closing loss. External arrivals end at that instant. Occupancy measurements end at 23:00, and individual visits are followed through departure.

**Compatible seating and counter blocking.** Groups of 1–3 require a small table and groups of 4–5 require a large table. In a hand-worked test, a large group finishes ordering at minute 3 and a small group at minute 4. A small table freed at minute 6 seats the waiting small group. The large group retains its counter until a large table becomes free at minute 11. Each seating event releases the corresponding counter and can start the next order immediately. [Regression tests](lab6/test_model.py)

## II. Scenario results and interpretation

The experiment replays 60 independently generated days under five configurations using seed 2026. Each alternative changes one type of capacity. Each estimate is a mean over days, and brackets give pointwise 95% intervals from 2,000 bootstrap resamples of days. Paired comparisons first take the difference within each day. Groups with immediate access contribute zero to wait averages. [Experiment code](lab6/__main__.py)

| Daily metric | Baseline | 108 parking stalls | 6 ordering counters | 24 tables (14 small, 10 large) | 2 checkouts per gallery shop |
| --- | ---: | ---: | ---: | ---: | ---: |
| Groups completing a visit/day | 694.48 [689.50, 699.62] | 717.97 [711.73, 724.15] | 699.30 [694.45, 704.25] | 703.33 [698.32, 708.42] | 697.38 [692.42, 702.65] |
| Total losses (% of arrivals) | 3.59 [2.96, 4.21] | 0.37 [0.27, 0.50] | 2.92 [2.38, 3.46] | 2.37 [1.91, 2.82] | 3.19 [2.58, 3.80] |
| Arrival to exit (min/parked group) | 52.46 [51.81, 53.15] | 53.02 [52.24, 53.80] | 50.97 [50.40, 51.56] | 49.82 [49.36, 50.27] | 50.67 [50.05, 51.31] |
| Queue before ordering (min/dining group) | 8.41 [7.44, 9.39] | 9.85 [8.68, 11.05] | 4.38 [3.65, 5.10] | 3.55 [3.06, 4.04] | 8.26 [7.30, 9.23] |
| Payment gate queue (min/parked group) | 0.21 [0.20, 0.22] | 0.28 [0.26, 0.31] | 0.23 [0.21, 0.24] | 0.24 [0.23, 0.25] | 0.25 [0.24, 0.26] |
| Small tables full (% of observation time) | 15.48 [14.35, 16.66] | 16.74 [15.57, 18.02] | 19.94 [18.44, 21.49] | 7.71 [6.94, 8.52] | 15.60 [14.55, 16.77] |
| Large tables full (% of observation time) | 19.19 [17.77, 20.60] | 20.85 [19.33, 22.40] | 22.64 [21.03, 24.28] | 8.06 [7.15, 8.93] | 19.24 [17.78, 20.70] |
| Shop A checkout queue (min/paying group) | 3.21 [2.89, 3.57] | 5.20 [4.52, 5.88] | 3.51 [3.12, 3.92] | 3.73 [3.36, 4.12] | 0.19 [0.17, 0.21] |
| Shop B checkout queue (min/paying group) | 3.40 [2.92, 3.92] | 5.01 [4.28, 5.78] | 3.56 [3.05, 4.11] | 3.76 [3.26, 4.29] | 0.19 [0.17, 0.22] |

**Baseline.** Checkout waits averaged 0.34 minutes at the supermarket, 3.21 at shop A and 3.40 at shop B. Groups of four or five held their ordering counter for an average of 1.27 minutes after preparation. Groups of one to three held it for 0.66 minutes. Closing prevented an average of 1.92 groups/day from completing any activity. Of those, 0.48/day missed dinner at 22:00. Full parking and a full exterior queue accounted for another 24.30 losses/day.

**More parking.** Thirty-six additional stalls reduced total losses by 3.21 percentage points [2.65, 3.76]. More admitted groups reached shops and food counters. The queue before ordering grew by 1.45 minutes per dining group [1.05, 1.89], and the mean arrival-to-exit time increased by 0.56 minutes [0.31, 0.83].

**More counters.** Two additional counters shortened the pre-order queue by 4.03 minutes per dining group [3.71, 4.34]. A prepared group then spent 1.03 additional minutes holding a counter while waiting for a compatible table [0.95, 1.11]. This shifted some delay from the ordering queue to the space occupied by finished orders.

**More tables.** Adding two tables of each size reduced blocked counter time from 9.06% to 3.14% of installed counter-minutes. Mean arrival-to-exit time fell by 2.63 minutes [2.34, 2.96], the largest reduction of the four capacity changes.

**More gallery checkouts.** Staffing two checkouts at each gallery shop and three at the supermarket brought the mean checkout wait to about 11 seconds per paying group in both A and B. Across all parked groups, the mean visit shortened by 1.78 minutes [1.52, 2.06]. The pre-order queue changed by −0.14 minutes per dining group [−0.38, 0.06], an interval that includes zero.

The model uses illustrative demand and cashier durations. The intervals describe variation between simulated Saturdays under those assumptions. [All 40 KPIs and paired changes](lab6/results.md) · [Scenario comparison figure](lab6/scenario-comparison.png)

From the repository root, reproduce the estimates and run the mall validation tests with Python 3.10 or newer.

```sh
python3 -B -m lab6 --days 60 --seed 2026
python3 -B -m unittest -v lab6.test_model
```
