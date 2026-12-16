# Recipe optimization readiness

**Decision — blocked.** No feature has verified recipe computability. Separating the historical forecast from a response to changed materials is essential. A prediction at a different covariate value cannot establish an intervention effect.

[Feature inventory](reports/day3/feature_registry.csv) · [Grade and plant eligibility](reports/day3/mixing_eligibility.csv) · [Calculation gates](day3_materials.py) · [Washing evidence](transformation_semantics_report.md)

| Category | Contents | Permitted use |
|---|---|---|
| Descriptive | Sampling, dispersion, reconstructed dates, unsupported fractions and other untested terms | Audit or hypothesis development |
| Forecasting | Client, time and released historical summaries | Conditioning variables only |
| Potential recipe | Candidate component means, ratios and contrasts after basis verification | Screen for future measurement work |
| Verified recipe | Empty | Only this category could enter a validated optimizer |

The feature table assigns one primary category per row. Potential recipe fields can also enter conditional forecasts. Status accepted means retained as historical control or reference proxy. It never authorizes changing a feature. Historical means of ratios, quantiles, lagged statistics and missingness cannot be calculated from proposed grade shares alone.

Potential decisions are grade shares, feed assignment, plant routing and downstream allocation if controllable. Grade variability, past Cs, calendar time, customer identity and publication delays are outside the current decision space. No operating setpoints have established controllability or allowed ranges. Reconcile client requirements, grades, inventory, throughput, routing, capacity and time-indexed balances before representing constraints.

## Required evidence

1. Resolve the TBT lower bound, Ni units and the assay crosswalk. Establish reference samples, measurement error, dry or wet basis, preparation, and a scale mapping validated across historical and plant streams.
2. Obtain LS/LF definitions and operating contexts. Measure paired feed, recovered product, waste, moisture, component concentrations and uncertainty. Check component conservation and held-out plant responses before deploying transformations. A missing coefficient and a measured zero must remain distinguishable.
3. Record realized grade routing, stock inventories, residence times, client deliveries, consumed quantities and process conditions. Validate mass balance at each stage. Reactor free sulfate, density, recovery and operating coefficient require separate evidence.
4. Establish a response domain jointly over compositions and conditions. Fold metadata flags marginal excursions past training minima or maxima. Strict pooled F7 exceeded at least one fitted feature range in 4, 7 and 8 of 24 origins across the three timings. A point inside every marginal range may still be outside the observed joint support. Block unvalidated extrapolation.
5. Predefine a meaningful effect size, constraints and an experimental plan with process owners. Evaluate replicated controlled changes under approved conditions, with independent material tracking and quality checks, before trusting counterfactual rankings.

The recipe gate requires explicit true evidence for every named prerequisite, including validation under changed inputs. Missing or unknown evidence fails closed. The mixing primitive separately checks compatible basis, verified recovered masses and numeric validity. These are software guards, not certification. Currently all 306 combinations fail physical eligibility. No verified industrial objective or numerical recipe recommendation is available.

## Day 4 decision and interfaces

The [optimization eligibility table](reports/day4/optimization_eligibility.csv) keeps all 306 grade, plant and property combinations blocked. The [material registry](reports/day4/material_registry.csv) preserves 102 measured-property definitions with original bounds and formulas. No nominal values were inferred. LS and LF still have no validated interpretation. The [recipe registry](reports/day4/recipe_computability_registry.csv) retains the Day 3 categories, reasons and experiments for provenance and adds explicit response and ranking flags. Use the [Day 4 assessment](reports/day4/chemical_feature_assessment.csv) for the newer predictive tests. Neither the model's training range nor its joint support check can supply missing process evidence.

### Client and cost evidence

The [client schema](reports/day4/client_specifications_registry.csv) is an inventory of unknown requirements. Its 273 entries comprise 28 candidate properties for each of eight Axe01 clients, 48 axis-specific Axe02 entries and one unresolved specification-grid record. No entry certifies a required property or a bound. The [audited field map](input_map.csv) and [workbook inventory](workbook_inventory.csv) identify dataset_01, CS Spec B2:O30 as a scope-by-month grid with anonymized label feature_f2ytnoe00a. The phrase “Cs Spec_Clients” cannot establish that a number is contracted, targeted or realized. There is no verified mapping to an actual-consumption numerator and denominator or to a signed client limit. This grid is excluded from both labels and enforceable constraints.

The [economic header audit](reports/day4/economic_header_audit.csv) screened 214 distinct source and measurement entries from the audited dictionaries and mapping and plant labels. Zero matched the recorded cost, price or currency patterns. A header search cannot exclude hidden or encoded terms. No verifiable tariff, quantity basis, currency or documented conversion of Cs into money was established. The [cost inventory](reports/day4/economic_cost_registry.csv) has four blank components for each of 18 tabulated grade and plant pairings. They are placeholders. Presence in the worksheet does not establish a route, and a blank cost cannot be treated as zero.

Use [day4.requirements](day4/requirements.py) independently of predictor selection.

- Supply the complete dated rule set to `quality(profile, rules, client, period)`. Profile values are triples of value, unit and measurement basis. Each Rule requires the client, property, optional minimum and maximum, unit, basis, hardness, inclusive start and end months, source and verification status. Missing fields, unsupported conversions or unverified rules block assessment. Margins are value minus minimum and maximum minus value. Negative margins identify violations subject to a numerical tolerance of 1e−9. Soft deviations remain visible. A result applies only to the submitted rules. Independent evidence of completeness is mandatory for an industrial decision.
- Use `target_bounds` with an explicit maximum, inclusive interval, or target value and nonnegative tolerance. The function never imports a criterion from an ambiguous sheet.
- Supply one verified, dated Cost for each required route and component to `costs`. Components are source, processing, transport and other documented contributions. Require a common basis, currency and client, no duplicate keys and nonnegative finite amounts. The contract owner must establish that charges are disjoint. No Cs surcharge or currency conversion is inferred.
- Use `readiness(evidence)` to list absent gates. Even fully populated boolean inputs cannot activate industrial ranking. The implementation requires a separately reviewed physical and response model before such a path can exist.

### Synthetic verification

The [mathematical design](inverse_optimization_design.md) has a separate [dimensionless solver](day4/inverse.py). Use this example in a development checkout.

~~~python
from day4.inverse import example, solve, verify

case = example(bound=0.6, scale=1)
result = solve(case)
if result["solver_status"] == "OPTIMAL":
    proof = verify(case, result["shares"], result["objective"])
    assert proof["valid"]
print(result["status"], result.get("reason"), result.get("conflict"))
~~~

The [input schema and cases](reports/day4/benchmark_cases.json) fix route order A, B, C and attributes u, v. The verified synthetic scope has its own affine response. The [solver records](reports/day4/solver_results.json) include numerical status, assumptions, profile and cost where defined, independent corner quality reports and response intervals. A deletion filter finds one irreducible set of conflicting inequalities conditional on the simplex. That set need not be unique. A diagnostic solve without domain constraints distinguishes extrapolation from other conflicts and never supplies a returned candidate.

| Artificial case | Outcome | Worst-case cost | Check |
|---|---|---:|---|
| Ceiling .60 | CONDITIONALLY FEASIBLE | 2.30 | Analytic lower bound, lattice and substitution |
| Ceiling .60, unit error scale | CONDITIONALLY FEASIBLE | 2.48 | Lattice and box corners, response .52–.60 |
| Ceiling .22 | CONDITIONALLY FEASIBLE | 3.44 | Lattice and substitution |
| Ceiling .22, unit error scale | INFEASIBLE | — | Capacity, upper v and ceiling conflict under uncertainty |
| Ceiling .10 | INFEASIBLE | — | Upper v and ceiling conflict on simplex |
| Missing cost | BLOCKED BY DATA | — | Solver skipped |
| Minimum u raised to .75 | OUTSIDE VALIDATED MODEL DOMAIN | — | Joint support conflict |
| Interval .45–.55 | CONDITIONALLY FEASIBLE | 2.45 | Both sides verified |
| Target .50 ± .02 | CONDITIONALLY FEASIBLE | 2.54 | Both sides verified |

At unit error scale the worst upper response requires .5u + v ≥ .44, while robust quality requires u ≥ .22. Thus the worst-case cost is at least 1.05 + 3 × .44 + .5 × .22 = 2.48. Equality is attained. The [independent candidate comparison](reports/day4/candidate_verification.json) also shows equal response .60 at distinct costs 2.30 and 2.40. The [145-case sweep](reports/day4/synthetic_tradeoff.csv) returned 125 conditional solutions and 20 infeasible cases. Every returned solution was checked by substitution. The artificial costs and constraints carry no industrial meaning.

![Dimensionless cost, feasibility and sensitivity](reports/day4/synthetic.png)
