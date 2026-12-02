# Lab 6 – Dynamics in a commercial and entertainment complex

A group arrives in one vehicle, shops and pays together, and occupies one table if it dines. In the baseline Saturday experiment, groups of four or five waited **1.26 minutes** for a table after ordering. Groups of one to three waited **0.66 minutes**. All 20 tables were simultaneously occupied for 3.61% of the observation window. A shortage of tables of the right size can keep a counter blocked even while another table is free.

## Reproduce the experiment

From the repository root with Python 3.10 or newer, run the experiment and the Lab 6 tests.

```sh
python3 -B -m lab6 --days 60 --seed 2026
python3 -B -m unittest -v lab6.test_model
```

The simulator and statistical analysis use the standard library. To regenerate all three figures with Matplotlib installed, add `--plot-dir lab6` to the first command. [Simulation code and baseline inputs](model.py) · [Experiment code](__main__.py) · [Full results](results.md)

## Clock and demand

The mall opens empty at 09:00. We observe occupancy until 23:00, a window of 840 minutes. Time-weighted measures stop then. The event calendar continues until every parked group leaves, so an exit after 23:00 contributes the group's full wait and sojourn.

| Clock interval | Vehicle arrival rates per hour | Operating rule |
| --- | --- | --- |
| 09:00–12:00 | 20, 30, 40 in successive hours | Shops and food court accept groups. |
| 12:00–18:00 | 35, 60, 90, 105, 75, 45 | The afternoon demand profile. |
| 18:00–21:00 | 55, 80, 60 | Shops accept entry strictly before 21:00. |
| 21:00–21:45 | 30 | New arrivals come for dinner. |
| 21:45–22:00 | 12 | On average, three vehicles arrive for dinner in this interval. |
| 22:00–23:00 | 0 | New vehicle arrivals cease. Groups in the food queue can still order, dine and leave. |

Arrivals follow a Poisson process with independent increments. The generator restarts its exponential clock at each rate boundary, including 21:45. The expected daily demand is **720.5 groups**, including 25.5 from 21:00 to 22:00. The morning and 18:00–21:00 rates and the cashier times below are illustrative inputs. They can be changed in the model. [Vehicle arrival schedule with evening detail](arrival-rates.png)

## Routes, resources and closing rules

Each group size from one to five has probability 1/5. Every group uses one parking stall and joins a queue once per purchase, order or exit payment. Size determines its table class. Walking, browsing, checkout, preparation, dining and gate-payment times are sampled per group with the same distributions for every size.

```mermaid
flowchart LR
    Car[Vehicle arrives] --> Lot{Stall free?}
    Lot -->|Yes| Park[Park]
    Lot -->|No| Outside{Room in exterior FIFO?}
    Outside -->|Yes| Wait[Wait for stall]
    Outside -->|No| Lost[Parking loss]
    Wait -->|Stall before 22:00| Park
    Wait -->|Still outside at 22:00| Closed[Closing loss]
    Park --> Hub[Concourse]
    Hub --> Shop[Supermarket or gallery shop]
    Shop --> Till[Store checkout FIFO]
    Till -->|Optional second gallery shop| Shop
    Hub --> Order[Food ordering FIFO]
    Till --> Order
    Order -->|Group of 1–3 holds counter until seated| Small[Small table]
    Order -->|Group of 4–5 holds counter until seated| Large[Large table]
    Till --> Gate[Payment gate FIFO]
    Small --> Gate
    Large --> Gate
    Gate --> Exit[Release stall and depart]
```

| Stage | Baseline | Duration in minutes or service rule |
| --- | --- | --- |
| Parking | 72 stalls, 12 exterior waiting places | A full lot sends vehicles to the exterior FIFO. A full exterior queue causes an immediate capacity loss. A parked group holds its stall through exit payment. |
| Walking | Unrestricted | A triangular (1, 2, 5) walk precedes each store, ordering counter or gate visit. |
| Supermarket | Unrestricted browsing, 3 cashiers | Browse for triangular (15, 25, 45) minutes, then join one shared checkout FIFO. One payment takes triangular (1, 3, 6) minutes. |
| Gallery A and B | Unrestricted browsing, 1 cashier in each shop | Each visit has triangular (10, 18, 32) browsing and (1, 2, 4) checkout minutes. Each shop has its own queue. |
| Food ordering | 4 counters, one FIFO | Preparation takes triangular (2, 4, 7) minutes. A finished order occupies its counter until a compatible table is available. |
| Dining | 12 small tables for groups of 1–3, 8 large tables for groups of 4–5 | One entire table per group. Meals take triangular (14, 24, 37) minutes from seating. A freed table goes to the longest-waiting finished order in its class. |
| Exit | 2 payment gates, one FIFO | Payment takes triangular (0.4, 0.8, 1.8) minutes. Gate **wait** ends when payment starts. |

Triangular parameters give minimum, mode and maximum. At a store door the clock decides admission. For example, a group that enters at 20:58 can browse, join the checkout queue at 21:03 and pay. A group reaching that door at 21:00 or later records one refused visit to that store. It may try the food court while the food queue is open or proceed to the gate.

At the food court, admission is decided **after the walk, at the ordering queue**. A group that joins at 21:59 can order after 22:00. A group that parks at 21:58 and walks for three minutes reaches a closed queue, then walks to the gate. At 22:00 all vehicles still waiting outside leave before any stall freed at that instant can admit them. No vehicles are generated after the cutoff.

## Time-dependent dining choices

| Decision | Off-peak probability of dining | 13:00–15:00 and 19:00–21:00 |
| --- | ---: | ---: |
| On parking, go directly to the food court | 15% | 40% |
| After paying at the supermarket or first gallery shop | 10% | 35% |
| After paying at the second gallery shop | 30% | 60% |

The peak includes its start and ends at the stated end time. The simulator evaluates the probability when the group **parks or finishes checkout**. A shopper who arrives at 12:40 and pays at 13:10 uses the lunch probability. Conditional on going shopping first, the supermarket/gallery weights are 40:35. Each gallery shop is equally likely as the first stop. A gallery group continuing to shop after the first checkout has a 65% chance of planning the other shop.

From 21:00, groups newly reaching a stall head for dinner. Groups already shopping can finish checkout and choose dinner using the off-peak probabilities until the food queue closes. A refused store entry triggers a dining decision based on the number of purchases already completed. A group with a closed destination can still use the payment gates at any hour. [Routing and event logic](model.py)

## What the KPIs measure

- **Arrival outcomes.** Each arriving group is counted once among completed visits, parking losses or closing losses. A closing loss means closing prevented the group from completing any shopping or dining. The dinner-closing subset includes groups still outside at 22:00 and parked groups that missed the food queue and completed no purchase. A parked group that misses its only activity still pays at the gate and counts as a physical departure.
- **Refused activities.** Each store reports the number of arrivals at its closed door and the percentage of that store's attempted entries. Food queue refusals use attempts at the counter. A group that paid in A and found B closed completed a visit and generated one B refusal. Stage refusal counts can overlap with an arrival outcome.
- **Waits and sojourn.** Checkout waits are measured separately for the three stores. At a till, ordering counter or gate, waiting runs from queue entry to service start. Table wait runs from order completion until seating, overall and by table class. Means count every eligible group once and include zero waits. Exterior wait and arrival-to-exit sojourn cover all groups that parked.
- **Occupancy and saturation.** Utilization is accumulated occupied resource-minutes divided by installed capacity × 840 minutes. Saturation is the fraction of these 840 minutes at full capacity. Tables have separate measures by class and a joint measure for the entire dining area. The fraction of completed orders blocked uses the availability of a *compatible* table at order completion. Blocked counter time is the integral of finished groups still at counters divided by installed counter-minutes.

## Capacity experiments

Each of 60 independent days is replayed under all five configurations. Arrival times, group sizes, potential service durations and routing draws are shared within a day. Different waits can change the time of a decision and thus the route followed. Each alternative changes one type of capacity.

![Mean visit duration, unserved groups and queue time before ordering in the five paired scenarios.](scenario-comparison.png)

| Capacity change | Completed groups/day | Paired change in arrival-to-exit minutes | Paired change in total losses, percentage points |
| --- | ---: | ---: | ---: |
| Baseline | 695.67 [690.63, 700.85] | Reference 52.44 [51.79, 53.10] | Reference 3.55% [2.94, 4.16] |
| Parking from 72 to 108 | 719.12 [712.92, 725.37] | +0.59 [0.34, 0.85] | −3.20 [−3.75, −2.65] |
| Ordering from 4 to 6 counters | 700.48 [695.53, 705.55] | −1.48 [−1.64, −1.32] | −0.66 [−0.78, −0.55] |
| Dining from 20 to 24 tables (14 small, 10 large) | 704.50 [699.47, 709.63] | −2.62 [−2.93, −2.32] | −1.21 [−1.47, −0.98] |
| Gallery checkouts from 1 to 2 per shop | 698.65 [693.80, 703.88] | −1.79 [−2.06, −1.53] | −0.41 [−0.56, −0.27] |

More parking admitted the most groups and increased the queue before ordering by 1.50 minutes per dining group [1.09, 1.94]. Extra counters reduced that queue by 4.01 minutes [3.69, 4.32] and increased the time a finished group held its counter by 1.02 minutes [0.94, 1.10]. Adding two tables of each size produced the shortest mean visit. The fraction of completed orders finding their own class full fell from 23.92% to 11.67%. [Food court blocking across the five scenarios](food-court-blocking.png)

The **More gallery checkouts** scenario uses three supermarket cashiers, two in shop A and two in shop B. At baseline, checkout waits in minutes per paying group were **0.34** at the supermarket, **3.23** at A and **3.43** at B. With the extra gallery cashiers, the corresponding means were **0.36**, **0.19** and **0.19**. The paired reductions at A and B were 3.04 minutes [2.71, 3.37] and 3.24 minutes [2.75, 3.76].

The baseline mean payment gate wait was **0.21 minutes**. An average of 24.27 groups/day were refused for parking capacity and 1.70 lost their entire visit to closing. Among the latter, 0.35 groups/day parked but reached the food queue too late. In all five scenarios the exterior parking queue was empty at 22:00 on all 60 days. The results table shows the exterior closing-loss count only when it occurs at least once. [Scenario KPIs and paired changes](results.md)

Brackets give pointwise 95% percentile bootstrap intervals from 2,000 resamples of whole days. Each eligible day has equal weight. For comparisons, the analysis resamples the within-day change from baseline. A mean with no eligible groups is undefined. A constant sample produces a zero-width bootstrap interval, which can occur for a rare loss that never appears in the simulated days. The intervals quantify simulation variability under the stated inputs.

## Validation

- With three single-person groups, one counter, one *small* table, one-minute orders and five-minute meals, seating begins at minutes 1, 6 and 11. In the first ten minutes the small table is full for nine and the counter is blocked for seven. Another test mixes sizes and verifies that a small table freed at minute 6 can serve a compatible group while an earlier large group waits until minute 11.
- Timestamp tests exercise store entry before and exactly at 21:00, post-closing checkout, the 13:00 and 19:00 routing decisions, meal admission immediately before and exactly at 22:00, a simultaneous stall release at 22:00, and a visit continuing past 23:00. Hand-worked cases check independent store cashiers, unweighted waits by group, and separate stage and vehicle outcomes.
- The uncongested fixed-route case equals the sum of walk, browsing, checkout, meal and service durations. Arrival counts are checked against Poisson expectations including the short late-evening interval. A one-stall system with exponential arrivals and payments also agrees with the transient two-state CTMC benchmark from an empty start.
- Each simulation checks resource capacity, that each blocked group holds a counter, that all queues drain, and that vehicle, store and order-to-table counts balance. [Executable validation suite](test_model.py)

## When a CTMC description works

A time-homogeneous continuous-time Markov chain requires the current state to determine the law of the next transition and its waiting time. Consider a constant Poisson vehicle arrival rate, independent exponential times for browsing, checkout, ordering, dining and payment, fixed routing probabilities, and instantaneous walking or explicitly modelled exponential travel stages. Group class and itinerary phase belong in the state whenever they change a future transition.

A sufficient state records free and occupied stalls, the exterior queue, browsing groups, active service at each station, occupied small and large tables, and blocked counters by required table class. FIFO queue order matters when the class of the next group affects seating or routing. Parking remains held throughout the visit, constraining which combinations of station occupancies are feasible.

For example, with $a$ active cashiers, individual exponential rate $\mu$ and routing probability $p_j$, checkout completions going to station $j$ have rate $a\mu p_j$. With $a_f$ counters preparing food, orders finish at rate $a_f\mu_f$. If the finishing group's table class is full, its counter becomes blocked. A class with $d$ occupied tables completes meals at rate $d\mu_d$. A meal completion can seat the oldest compatible blocked group and release its counter in the same transition. A gate completion can release a stall and admit a waiting car. Off-diagonal transition rates follow from these rules and each diagonal is the negative sum of the outgoing rates.

**Blocking can be Markovian** when the state records which counters are preparing and which are blocked, together with the required table classes. Four occupied counters can have a preparation-completion rate anywhere from zero to $4\mu_f$. A count of occupied counters alone loses that information. Holding a stall across stages and holding a counter until seating also couple the stations, invalidating classical independent-node Jackson network formulas.

Three features of this Saturday model require additional information.

1. For a service duration $S$ of age $a$, the chance of another $s$ minutes is $P(S>a+s)/P(S>a)$. This depends on age for the model's triangular durations. An occupancy-only chain loses the remaining service times. Continuous ages or a larger, approximate phase-type model can represent them.
2. A group finishing its second shop has a different dining probability from one finishing its first. Queue composition also matters because small and large groups cannot exchange tables. Finite route and group classes can encode this history under otherwise memoryless assumptions.
3. Arrival intensity, food choices and admission rules change with the clock. Under exponential durations a time-inhomogeneous generator could describe the stochastic intervals, with scheduled boundary updates at closing. A single stationary distribution would miss the lunchtime queue, evening demand and the final drain.

Discrete-event simulation retains the actual clock, route history and scheduled completion times. Its conclusions depend on illustrative arrival rates, uniform group sizes, the absence of table sharing, and the assumed group-independent service times. Field observations of group composition and checkout duration would allow these inputs to be calibrated.
