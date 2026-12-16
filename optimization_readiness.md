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

The recipe gate requires explicit true evidence for every named prerequisite, including validation under changed inputs. Missing or unknown evidence fails closed. The mixing primitive separately checks compatible basis, verified recovered masses and numeric validity. These are software guards, not certification. Currently all 306 combinations fail physical eligibility. There is no solver objective or numerical recipe recommendation.
