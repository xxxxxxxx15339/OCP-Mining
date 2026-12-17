# Cs feature and inverse review

Run `python cs_review.py` from the repository root with requirements.txt installed. These are internal exploratory results. The twin and the frozen research models are unchanged.

## What the historical data support

We compared 16 Ridge specifications on each of two date policies. The same 36 development months cover 285 client observations. The target is the monthly mean of client ratios. For each of 24 months in 2022–23 we used the supplied month's profile and earlier outcomes only. Training starts in 2021. Training medians and scaling are refit each month. Inner errors start after six prior months and select the penalty. The core predictions match Day 6 Ridge_A within 1e-12. This is same-month estimation. The policies reuse observations and 2024 remains untouched.

See scores.csv and predictions.csv. Wins count lower errors than core. Supported counts use the Day 6 historical support guard on the raw fields. MAE includes all 24 months, even unsupported ones. O, D, S, L, F, E, R, Q, J and B represent provisional P2O5, CaO, rock sulfate, MgO, CO2, Cd, total Si, reactive Si, iron oxide and aluminium oxide respectively. Total Si is only a proxy for the twin's SiO2. No conversion was presumed. Ratios use D/O and S/O. Net uses 1.699565 D/O minus (98/96) S/O. Net_Mg adds L/O. Other groups use raw values.

Strict core MAE was 0.007769. Removing phosphate, lime or sulfate increased it to 0.008188, 0.008271 or 0.008348. Adding continuous MgO raised it to 0.008463. Seven proxies gave 0.008369 with zero supported months. Total Si narrowly led on context, 0.007982 versus 0.008088, with only three supported months. Small differences on reused development data do not establish superiority. The four-input Ridge comparison cannot test a stepped operating rule. Strict historical L spans 0.814–1.248 and O spans 53.17–57.81, so applying the thresholds literally would produce only one class and phosphate is on a different scale from the simulated recipes. Confirm assay identity, dry basis, units and sampling point before any physical calibration.

## Equation and solver

For phosphate P, lime C, rock sulfate R and free sulfate S, the worksheet model is

    g = [(1.699565 C − (98/96) R)/P + (98/96) S/(density × k)] / recovery
    predicted Cs = level + phi × (g − reference) + client gap

The [EPA wet-process description](https://www.epa.gov/sites/default/files/2020-09/documents/8.9_phosphoric_acid.pdf) supports calcium sulfate formation. The [AFA technical proceedings, p. 174](https://www.arabfertilizer.org/uploads/events/3/files/120717144118_proceeding.pdf#page=174) support greater acid demand at higher CaO/P2O5. The negative rock sulfate term is consistent with a credit if the assay measures sulfate already balancing calcium. Its availability needs verification. Free sulfate is a separate positive operating requirement. [Impurity crystallization experiments](https://pubs.acs.org/doi/10.1021/ie000478b) support process effects from impurities. None of these sources establishes the plant's MgO cutoffs, correction factors, recovery or calibration.

In plans.csv each row is an annual JFC 1 ceiling with default other clients. The 187 feasible profiles passed every client's forward ceiling within 1e-6. Including the single infeasible-case fallback, independent worksheet replay differed by at most 1.34e-15. Counts describe sampled profiles, not all solutions. Margin_ok checks existence of a separate tightened plan. The cheapest displayed plan can sit at the ceiling. Daily delivery was outside this check.

The sensitivity.csv file changes one input at a time from [30.2, 50, 0.5, 2, 5, 6, 10] in twin order. These are equation probes, not feasible blend changes. In rounding.csv only MgO is rounded to two decimals as a stress scenario. The minimum recipe moves from 3.003900 to 3.008280. The 0.000001 solver offset only handles strict inequalities. For operational use, measure assay uncertainty and evaluate both adjacent classes when an uncertainty interval crosses a cutoff. Compare those predictions against paired plant free sulfate and Cs readings near both cutoffs, then validate recipes prospectively by client. Keep SiO2, CO2 and Cd available for quality limits.
