# Client requests: comparison and updated plan

Status: **approved by the user on 2026-12-17**, with 3.12 as the usual Cs limit of the clients without a request, and a
request replacing the client's usual consumption during its period. It has priority over the rest of the "detailed chain"
plan and over tasks 4 to 11 of the learning plan.

## 1. Goal

Each client is one entity. It sends a request (quantity, period, maximum Cs, partial composition). The platform
answers yes, no with the reason and the closest possible request, or a counter-offer justified by cost, then keeps
the answer in the client's history. An accepted request is reserved before the next one is checked.

## 2. Comparison

| Vision | Exists today | Decision |
|---|---|---|
| One client = one entity | 12 named clients on the map and in the history, but the optimizer, the daily run and the order page know two groups, "Client A" and "Other clients" | **Change**: the groups disappear everywhere |
| Add, rename, remove clients | Checked and saved by `twin/layout.py`; no page | **Keep, add the page** |
| Client history | Consumption, Cs and rock received are simulated (182 days + the run); no requests | **Keep, add** requests, answers, decisions |
| Usual Cs gap used in the choice | The gap exists, only for display | **Change**: estimated from the history, used by the optimizer |
| Quantity and period | Yearly demand only | **New** |
| Min and max on 7 elements | P2O5 floor only | **New** |
| Chain limits with stocks and time | Yearly plan without stocks; 28-day daily plan for two groups | **Change**: weekly plan, every client apart |
| Lowest total cost, acid included | Done | **Keep** |
| Other possible profiles | Cs model page, for "Client A" | **Keep**, for the chosen client |
| Counter-offer at the cheapest Cs | One fixed step of 0.05 | **Change**: search |
| Reserve accepted requests | None | **New** |
| Recipe on the map | Map draft with every client, line, tank and batch | **Keep the draft, add the recipe** |

Dropped: "Client A / Other clients", "under negotiation", Client A's share, the fixed step, the Client order page,
the counter-offer box of the Chain page. Postponed: the rest of the detailed-chain panels and configuration page
(after step 5), then PI/LIMS delay, learning, washing trials, RL strategy.

## 3. What a throwaway test showed (synthetic numbers, 4 weeks, 12 clients + export planned apart)

- One full plan takes 0.25 s for 4 weeks, 0.7 s for 8, 2 s for 12. No integer program is needed.
- JFC 1, others allowed up to 3.12: cheapest Cs 3.11; down to 3.04 it costs at most $0.05/t more, 3.03 +$7,
  3.02 +$19, 3.01 +$60, 3.00 impossible. The chain gives the good rock to this client and the rest to the others,
  inside their limits. It becomes expensive when the good rock runs out.
- Others at 3.08: every lower Cs costs; 3.08 +$11/t, 3.04 +$20/t. So the usual limit of the other clients decides most answers.

## 4. Rules fixed here (my calls unless stated)

1. Quantity = t of P2O5 in the rock; the page also shows about how many t of rock. A fixed rock tonnage would push the
   optimizer towards poor rock.
2. During the delivery period the request **replaces** the client's usual consumption.
3. A client without a request keeps its usual consumption and its own usual Cs limit (start: 3.12, editable per client).
4. "Today" is the day shown on the Chain page: its stocks and the stops known that day. Period: 1 to 8 weeks, starting
   at least 2 days later (pipeline time). Limits hold on each delivery week.
5. Predicted Cs = Cs model + the client's usual gap. Gap = mean of measured minus predicted over its last 26 weeks,
   pulled towards 0 when there are few weeks; 0 under 8 weeks.
6. Plans keep 0.010 under the accepted Cs, as the daily coordinator does. "Lowest Cs" includes this margin.
7. Reserved (user's rule, literal): the accepted recipe's ore, washing, pipeline, dryer and stock amounts are taken out
   before the next request is checked. The recipe is not rearranged later by another request.
8. Loading points: the optimizer chooses mine x ore quality x washing route; the split between loading points follows
   their weight and mix. The page says so.
9. Commitments are never broken by a plan: when a stop makes a delivery impossible, the run delivers less and asks,
   it never goes above the accepted Cs or outside the composition.

## 5. Decision (engine)

`twin/requests/plan.py`: weekly linear program, one block of variables per client. Sulfate class (MgO) of the
requesting client: the three are tried; the others keep the lowest one.

a. A rock exists? Same limits, no capacity. b. The chain can deliver it, others served, commitments reserved?
c. Cheapest plan, acid included.

- **Counter-offer:** solve without the Cs limit for this client = lowest total cost; then the lowest Cs that stays within
  $0.10/t of it (the curve is flat: no reason to ask the client for more acid than needed). Offered when the saving is at
  least `coordinator.min_saving` ($0.5/t of this client's P2O5). Shown: rock cost saved, extra acid the client pays, acid
  change at the other clients, net gain, and the price cut that covers the client's acid plus its part of the gain
  (slider, 50 % at the start).
- **No:** each limit is relaxed alone, the smallest change that makes the request possible: Cs, each element's min or max,
  quantity (largest deliverable), each capacity (tonnes missing). If no single change is enough: the smallest set together.
  Each one has a button that puts it in the form.
- **Other profiles:** lowest Cs, closest to the rock received today, least washing. Each is a full plan.

## 6. Storage

SQLite file `twin/saved/history.db` (git-ignored): clients (stable id, so a rename keeps the history; removed = archived),
requests, answers (with recipe and reserved amounts), decisions. Every answer is written when it is given, refused ones
included. A client with a delivery in progress cannot be removed. Later it also receives the PI and LIMS history.

## 7. Steps (test first, one commit each, no push)

1. **Clients and storage.** Stable ids, usual Cs limit, groups out of `Layout`, database, gap from history.
2. **Decision engine.** Plan, yes/no/counter-offer, blocking limit, other profiles, reservations.
3. **"Client requests" page.** Clients (add, rename, remove), history, form, answer, accept or refuse. Replaces Client order.
   *Here the three "done when" points can be checked by the user.*
4. **Map with the recipe.** Finish the draft; a selected request lights its path: loading points, ore qualities, washing
   routes, tanks, pipe, client. Click on a part opens its panel (mine, stock, washing, pipe, client).
5. **Daily run per client.** World, coordinators and weekly Cs by named client; accepted requests delivered in the run;
   groups removed from the engine, the scenarios, the Cs model page and the test bench.
6. **Rest of the detailed chain and documents.** Configure page (sources, lines, tanks), stock link example, README,
   design document, French report.

## 8. Checks

- Yes (JFC 1, 3.08), counter-offer (JFC 1, 3.02), no (E, 3.00), and no for an element (Cd at most 4 ppm), each by a test and
  in the browser; three different clients with three different answers; all found in the history after a restart.
- Every recipe re-checked by a separate checker: tonnes, capacities, limits, other clients, reservations.
- Accept one request, then ask again: the reserved tonnes are gone for the next one.
- Edge cases: empty composition, min above max, quantity 0, a period during a stop, a new client without history, names with
  `<` or `&`, 2 and 16 clients, removal during a delivery, damaged database, request already answered twice.
- Steps 1 to 4 do not change today's runs. Step 5 does (the optimizer plans each client apart): old and new compared and explained.
- Full suite, independent review, then the user's copy is updated.

## 9. Not included

Real PI, LIMS or price data; a contract or an email to the client; several requests solved together (first accepted, first
served); learning of the gap beyond the average of the history.
