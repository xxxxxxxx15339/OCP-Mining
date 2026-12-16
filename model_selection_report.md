# Development model selection

**Retain A1 for the chemistry reference.** The [predefined rule](master_pipeline_protocol.md) requires a positive gain at all 12 combinations of timing, reconstruction policy and weighting, at least three winning strict client-weighted half-years per timing, and positive lower four-month block bound against A1 for strict L1-C1. No candidate cleared it. This conservative rule is a research design choice. There is no documented minimum economically important change.

## Reading the comparison

All model cells use the same 189 client-month keys and 24 validation origins. The [scores](reports/day4/forward_model_scores.csv) include equal-month scoring, signed prediction bias, RMSE, R², training support and complexity. [Client and half-year splits](reports/day4/segment_scores.csv) include every model. [Paired comparisons](reports/day4/paired_model_comparisons.csv) identify the strongest historical-only comparator in each setting, plus A1, the appropriate parent and the simplest other model within 1% of MAE where one exists. That last comparison has 895 of 948 possible entries. The remaining 53 have no qualifying peer. The complexity measure counts nonzero slopes or retained latent dimensions, with archived retained feature counts for earlier models. This is a heuristic, especially across model classes.

The strongest strict historical comparators are B5, T and T in timing order. A1 gains −.000033, +.002077 and −.002185 against them. Only the middle timing favors A1 in mean error. The strict Bayesian core fit has the lowest first two MAEs, but loses to A1 with older chemistry. Its L1-C1 advantage includes zero in every block-length check. Core Elastic Net beats A1 by at least .000023 across all 12 summaries, wins only 3, 2 and 2 of four strict half-years and has a four-month L1-C1 range of −.000283 to .000435. It uses the same three properties.

## Tuning and component evidence

All screens and projections are fitted inside each chronological training set. [Origin traces](reports/day4/hyperparameter_selection_by_fold.csv) store retained names, preprocessing, inner dates, mean losses, selected parameters and fallbacks for every new forecast. [Archived folds](reports/day3/feature_selection_by_fold.csv) cover the fixed references. The 8,640 new outer fits comprise 60 models × 24 months × three timings × two policies. No retrospective profile score entered selection. The fixed E0 and E1 predictions independently reproduce A1 and A3 within 1e−12 on unrounded values.

- Strict core Ridge chose α = 256 on 43 of 72 origins, 64 on 26 and 16 on three, including fallbacks. Equal-month training changed the three pooled core MAEs from .014479, .014690, .017632 to .014476, .014683, .017573. Each month has the same total weight in this variant and total weight remains the number of clients observed across training.
- Relative to **tuned core Ridge**, adding F gives gains of .000048, .000128 and −.000067. The larger gains sometimes reported relative to A1 also include changing the regularizer. Q and R together, and the oxide pair, did not yield a robust extension.
- Elastic Net selected (.002, .5) throughout the strict E0 runs. In strict L1-C1 E7, F was nonzero in 10/24 fits, Q in 9 and B in 4. L was nonzero in 24. This variability and shared information prevent a unique effect interpretation.
- Targeted PLS on E0 and E4 used one component in all 72 strict fits for each. E7 used one on 68, two on two and three on two. PCR E0 used one on 68 and two on four. In strict L1-C1, core PLS and PCR captured on average 74.73% and 74.76% of standardized X variation. Their MAEs were .014637 and .014657. PLS E7 captured 57.50% and scored .015161. X reconstruction measures input variation. Forecast loss and R² measure predictive performance.
- The minimum adjacent absolute first-direction cosine in strict L1-C1 was .9990 for PLS E0 and .9959 for PLS E7. Expanding windows overlap substantially. Stable directions can coexist with poor forecasts. See [directions and slopes](reports/day4/coefficients_by_fold.csv) and [component diagnostics](reports/day4/component_stability.csv).

## Physics-informed checks

H1 calibrates the raw proxy. For H2, the matched E9 minus E1 comparisons yield gains of −.000568, −.001050, −.000140 for tuned Ridge, −.000385, −.000398, −.000097 for PLS and −.000550, −.000648, +.000014 for Bayesian Ridge. Adding the proxy to E4 in tuned Ridge gains .000075 and .000171 at C1 then loses .000036 at C2. Adding raw carbonate ratios instead gives −.000044, +.000040, +.000012. These are numerical hypotheses without a physical conversion.

H3 uses the Fixed_E0 prediction as an offset and Ridge on F and L to explain historical rolling one-step errors under each timing. Its coefficient rows describe the correction. The base coefficients are recorded separately under Fixed_E0. It reverts to the core for 1, 3 and 4 early strict validation origins because fewer than six released errors exist. In L2-C2 it gains .001899 against A1 with range −.000968 to .004984 and still trails T. It loses at both C1 timings. H4 adds one standardized squared proxy term and trails A3 at every timing. No complete simulator is claimed.

![Algorithms, timings, clients and complexity](reports/day4/comparisons.png)
![Paired gains with four-month blocks](reports/day4/paired.png)

## Complete matrix

The [registry](reports/day4/experiment_registry.csv) gives ordered inputs, parents and grids. Names without an algorithm prefix are inherited. Bare E0 and E3 are earlier context and hybrid models, while algorithm suffixes designate the Day 4 feature groups. Fixed_add letters refer to historical assay columns. The tables below give client-month MAE. Dates are strict or contextual as of each forecast cutoff. No combined-policy winner was selected.

| Model | Strict L1-C1 | Strict L2-C1 | Strict L2-C2 | Context L1-C1 | Context L2-C1 | Context L2-C2 |
|---|---:|---:|---:|---:|---:|---:|
| B0 | 0.036082 | 0.036859 | 0.036859 | 0.036082 | 0.036859 | 0.036859 |
| B1 | 0.038142 | 0.039777 | 0.039777 | 0.038142 | 0.039777 | 0.039777 |
| B2 | 0.015380 | 0.018120 | 0.018120 | 0.015380 | 0.018120 | 0.018120 |
| B3 | 0.014786 | 0.018294 | 0.018294 | 0.014786 | 0.018294 | 0.018294 |
| B4 | 0.015575 | 0.018817 | 0.018817 | 0.015575 | 0.018817 | 0.018817 |
| B5 | 0.014536 | 0.017549 | 0.017549 | 0.014536 | 0.017549 | 0.017549 |
| B6 | 0.016466 | 0.019372 | 0.019372 | 0.016466 | 0.019372 | 0.019372 |
| B7_full | 0.014803 | 0.018150 | 0.018150 | 0.014803 | 0.018150 | 0.018150 |
| E0 | 0.015155 | 0.017212 | 0.017563 | 0.015155 | 0.017212 | 0.017563 |
| T | 0.015912 | 0.016726 | 0.015329 | 0.015912 | 0.016726 | 0.015329 |
| A1 | 0.014569 | 0.014649 | 0.017514 | 0.014674 | 0.014773 | 0.017849 |
| A3 | 0.014705 | 0.014833 | 0.017883 | 0.014713 | 0.014853 | 0.017941 |
| E3 | 0.014832 | 0.015796 | 0.018793 | 0.014879 | 0.015858 | 0.018931 |
| F1_pooled | 0.014633 | 0.014761 | 0.017530 | 0.014707 | 0.014868 | 0.017860 |
| F2_pooled | 0.014631 | 0.014729 | 0.017939 | 0.014560 | 0.014689 | 0.018145 |
| F3_pooled | 0.014625 | 0.014721 | 0.017967 | 0.014548 | 0.014676 | 0.018166 |
| F4_pooled | 0.015819 | 0.016318 | 0.019363 | 0.015823 | 0.016361 | 0.019355 |
| F5_pooled | 0.015771 | 0.016831 | 0.019091 | 0.015959 | 0.017215 | 0.019068 |
| F7_pooled | 0.015493 | 0.015790 | 0.018909 | 0.015304 | 0.015637 | 0.019254 |
| Fixed_E0 | 0.014569 | 0.014649 | 0.017514 | 0.014674 | 0.014773 | 0.017849 |
| Fixed_E1 | 0.014705 | 0.014833 | 0.017883 | 0.014713 | 0.014853 | 0.017941 |
| Fixed_E2 | 0.014569 | 0.014616 | 0.017900 | 0.014489 | 0.014553 | 0.018137 |
| Fixed_E3 | 0.015492 | 0.015805 | 0.018561 | 0.015337 | 0.015661 | 0.018835 |
| Fixed_E4 | 0.015516 | 0.015806 | 0.018725 | 0.015312 | 0.015639 | 0.019098 |
| Fixed_E5 | 0.015552 | 0.016423 | 0.019000 | 0.015712 | 0.016770 | 0.018977 |
| Fixed_E6 | 0.014862 | 0.015181 | 0.018768 | 0.014942 | 0.015228 | 0.018696 |
| Fixed_E7 | 0.017349 | 0.018432 | 0.020500 | 0.017304 | 0.018454 | 0.020696 |
| Fixed_E8 | 0.014756 | 0.014843 | 0.017700 | 0.014773 | 0.014911 | 0.018074 |
| Fixed_E9 | 0.015410 | 0.015675 | 0.019025 | 0.015180 | 0.015424 | 0.018984 |
| Fixed_E10 | 0.015493 | 0.015790 | 0.018909 | 0.015304 | 0.015637 | 0.019254 |
| Fixed_E11 | 0.015558 | 0.015832 | 0.018745 | 0.015311 | 0.015651 | 0.019121 |
| Ridge_E0 | 0.014479 | 0.014690 | 0.017632 | 0.014684 | 0.014665 | 0.017846 |
| Ridge_E1 | 0.014885 | 0.014964 | 0.017950 | 0.014920 | 0.015089 | 0.018068 |
| Ridge_E2 | 0.014432 | 0.014562 | 0.017699 | 0.014359 | 0.014642 | 0.017885 |
| Ridge_E3 | 0.015083 | 0.015425 | 0.017815 | 0.014981 | 0.015982 | 0.017926 |
| Ridge_E4 | 0.014955 | 0.015871 | 0.017827 | 0.014808 | 0.015383 | 0.017947 |
| Ridge_E5 | 0.014908 | 0.015293 | 0.017263 | 0.015033 | 0.015243 | 0.017389 |
| Ridge_E6 | 0.014599 | 0.014723 | 0.017765 | 0.014778 | 0.014776 | 0.017727 |
| Ridge_E7 | 0.015326 | 0.016084 | 0.017810 | 0.015156 | 0.015684 | 0.017812 |
| Ridge_E8 | 0.014931 | 0.014869 | 0.017886 | 0.014890 | 0.015017 | 0.018074 |
| Ridge_E9 | 0.015453 | 0.016013 | 0.018090 | 0.015070 | 0.015637 | 0.018665 |
| Ridge_E10 | 0.014880 | 0.015700 | 0.017863 | 0.014768 | 0.015213 | 0.017973 |
| Ridge_E11 | 0.014999 | 0.015831 | 0.017815 | 0.014757 | 0.015203 | 0.017926 |
| Elastic_E0 | 0.014492 | 0.014624 | 0.017456 | 0.014597 | 0.014733 | 0.017740 |
| Elastic_E4 | 0.015730 | 0.016704 | 0.018200 | 0.015514 | 0.016151 | 0.018550 |
| Elastic_E7 | 0.017476 | 0.018815 | 0.020071 | 0.017325 | 0.018812 | 0.020034 |
| PLS_E0 | 0.014637 | 0.014718 | 0.017133 | 0.014718 | 0.014823 | 0.017684 |
| PLS_E1 | 0.014794 | 0.014933 | 0.017797 | 0.014795 | 0.014948 | 0.017861 |
| PLS_E4 | 0.014648 | 0.014729 | 0.017487 | 0.014488 | 0.014599 | 0.017953 |
| PLS_E5 | 0.014975 | 0.015153 | 0.018233 | 0.014892 | 0.015059 | 0.018792 |
| PLS_E6 | 0.015309 | 0.014889 | 0.017495 | 0.015243 | 0.015113 | 0.017779 |
| PLS_E7 | 0.015161 | 0.017213 | 0.018405 | 0.015674 | 0.016391 | 0.018874 |
| PLS_E9 | 0.015179 | 0.015331 | 0.017894 | 0.014896 | 0.015022 | 0.017718 |
| PCR_E0 | 0.014657 | 0.014748 | 0.017151 | 0.014700 | 0.014803 | 0.017330 |
| PCR_E4 | 0.014513 | 0.014555 | 0.017623 | 0.014366 | 0.014443 | 0.017532 |
| PCR_E5 | 0.014991 | 0.015675 | 0.016621 | 0.014795 | 0.015192 | 0.016730 |
| PCR_E6 | 0.015682 | 0.015391 | 0.017150 | 0.015730 | 0.015175 | 0.017188 |
| PCR_E7 | 0.015164 | 0.015113 | 0.016958 | 0.015016 | 0.015164 | 0.016861 |
| Bayes_E0 | 0.014393 | 0.014469 | 0.017637 | 0.014510 | 0.014625 | 0.017739 |
| Bayes_E1 | 0.014712 | 0.014847 | 0.018036 | 0.014714 | 0.014864 | 0.018061 |
| Bayes_E4 | 0.014892 | 0.015079 | 0.017724 | 0.014739 | 0.014924 | 0.017764 |
| Bayes_E7 | 0.015570 | 0.016240 | 0.021202 | 0.015430 | 0.016030 | 0.021060 |
| Bayes_E9 | 0.015262 | 0.015495 | 0.018022 | 0.015051 | 0.015236 | 0.017942 |
| Ridge_E0_month | 0.014476 | 0.014683 | 0.017573 | 0.014681 | 0.014661 | 0.017781 |
| Ridge_E4_month | 0.014951 | 0.015866 | 0.017768 | 0.014805 | 0.015380 | 0.017885 |
| Fixed_add_B | 0.014730 | 0.014854 | 0.017622 | 0.014797 | 0.014942 | 0.017909 |
| Fixed_add_C | 0.014753 | 0.014938 | 0.017112 | 0.014786 | 0.014918 | 0.017166 |
| Fixed_add_E | 0.015558 | 0.015814 | 0.016542 | 0.015375 | 0.015603 | 0.016808 |
| Fixed_add_G | 0.015720 | 0.015816 | 0.019585 | 0.016229 | 0.016364 | 0.019992 |
| Fixed_add_I | 0.014834 | 0.014995 | 0.017946 | 0.014992 | 0.015134 | 0.018192 |
| Fixed_add_J | 0.014773 | 0.015054 | 0.018678 | 0.014855 | 0.015098 | 0.018460 |
| Fixed_add_K | 0.014887 | 0.015223 | 0.019771 | 0.014973 | 0.015148 | 0.019782 |
| Fixed_add_M | 0.015422 | 0.015494 | 0.019065 | 0.015560 | 0.015664 | 0.019718 |
| Fixed_add_N | 0.015584 | 0.015698 | 0.019841 | 0.015784 | 0.015991 | 0.020626 |
| Fixed_add_P | 0.014531 | 0.014589 | 0.017652 | 0.014749 | 0.014862 | 0.018271 |
| Fixed_add_Q | 0.015436 | 0.015834 | 0.019328 | 0.015464 | 0.015850 | 0.019568 |
| Fixed_add_R | 0.015143 | 0.015951 | 0.017026 | 0.015344 | 0.016291 | 0.017083 |
| Residual_H3 | 0.015462 | 0.015441 | 0.015615 | 0.015242 | 0.015027 | 0.015606 |
| Curve_H4 | 0.014866 | 0.014919 | 0.019421 | 0.014799 | 0.014895 | 0.019403 |
