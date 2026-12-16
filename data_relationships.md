# Lineage and join audit

Prefixes 0, 1 and 2 denote the supplement, dataset_01 and dataset_02 respectively. Suffixes follow sheet order. Only supplement history and recovery explicitly identify Axe01. The train structure is consistent with reported Axe02 and the group grids with Axe01. Neither anonymized workbook names the axis or maps its clients to the supplement. Never equate groups by row position or name guesses.

~~~mermaid
flowchart LR
 T["1.1–1.3 train streams"] -. "calendar only" .-> S["1.4 CS Spec"]
 H["2.1 hidden subset"] -->|"1,479 exact projections"| P["2.2 profile"]
 P -. "consumption unknown" .-> K["0.3 monthly client Cs"]
 Y["0.2 recovery"] -->|"357 client-months"| K
 A["0.3 ACS and ACP"] -->|"formula"| K
 U["2.3 anonymous"] -->|"358 group-months"| V["2.4 anonymous grid"]
 V -. "metric ID only, year missing" .-> W["2.5 + Objectif"]
 X["0.1 simulator"] -. "units and mappings unresolved" .-> K
~~~

reports/joins.csv gives unique matches, unmatched left and right, excess rows and many-to-many counts. Calendar-only comparisons ignore scopes and are upper bounds. Empty date sets for simulator and undated grid mean no testable join. The supplement's monthly component, Cs and yield series should join 1:1 by client-month after selecting metric. Joining yield directly to all historical metrics gives 358 matches with 261 right-only keys and multiple right records. At eligible Cs grain only 357 match, 205 Cs-only and one yield-only. The anonymous group-month join has 358 matches, 349 grid-only keys and many metrics per group. Metric-specific intersections use numeric cells. No authorized crosswalk between the two identifier systems. Sheet_05 reuses the metric token in Sheet_04 rows 131–138. Three of five non-objective group IDs occur there, but the year is missing. Do not assign one. 

Train plus timestamp repeats within streams. Between pairs 1/2, 1/3 and 2/3 there are 23, 1 and 3 exact candidate key intersections. No evidence these denote the same shipment. Each stream overlaps the specification grid in all its dated months, but the three positions in each annual block are only explicitly named in 2026. Matching by month multiplies records by all three positions. No actual Cs established. record_day has no proven delivery semantics. Only 1.1 includes dispatch_id and unload_day. Unloading does not establish processing. No verified consumed mass, dry/wet basis, inventory path or recipe timestamp. Anonymous fields could include additional operating data.

2.1 has no client key. All 1,479 raw dates plus ten common attributes match 2.2 exactly, leaving 360 visible-only rows. This demonstrates overlap only on that projection. Do not stack or independently multiply by eight clients. Shared profile to distinct client outcomes is potentially 1:many after aggregation, currently many:many at raw month grain. Per client, 2.2 overlaps 45–47 candidate months and 2.1 overlaps 33–35. Consumption attribution remains unverified. 2.3 and 0.2 have the same 45 header months, yet January 2021 first-row values D3 and E3 are 116.71827 and 92.29661. The coordinates do not prove correspondence or a conversion. Scale compatibility unknown.

## Brief and conflicts
Mine_AI_Cracking_Rock_Profile.pdf cited in OCP_Rock_Profile_contexte_complet (1) (1).md §2 is absent. That summary lines 80–96 and 292 reports BPL or P₂O₅ plus CaO/P₂O₅, absolute error on a different period, explanation, bias, stability and profile comparisons. Treat as provisional. About_Hackathon.pptx slide 1 defines sulfur per Element 1 production in kt/kt, distinct from ACS per ACP in the workbook. No conversion established. WhatsApp Image 2026-12-15 at 20.18.36 (1).jpeg, Approach & Methodology, discusses compositions, recovery, capacity, sulfuric acid use and variance. No primary evidence of mandatory regression form, simulator, objective function, constraints or scoring thresholds. Earlier CS_report.pdf p1 favors Axe02, but the spec grid alone cannot support that conclusion. Iron flotation materials have no identified Cs lineage and were excluded.

## Corrected development intersections
The preceding all-period joins describe structural coverage only. Original shared fields match on 497 strict development rows from 2.1 within 777 in 2.2, leaving 280 additional visible rows. The all-period raw projection comparison is an inventory duplicate check only. Keep 2.1 separate. Do not pool the two profile streams or draw random training splits from either.

[Sample counts](reports/sample_size_audit.csv) and [shared exposure](reports/shared_exposure_audit.csv) count distinct ordered monthly vectors as descriptive histories. Client coverage varies by month. Both strict and retrospective 2.2 contribute 36 unique observed monthly sequences paired to 285 development outcomes. This is calendar coincidence. Verified independent material histories remain unknown.

The recovery series also has 285 numeric matches within development. It has 286 numeric entries in total during development. This second count of 285 comes from the yield join. It cannot be substituted for or multiplied by the numeric chemistry overlap. The per-input evidence and scenario requirements are recorded in [mapping registry](reports/mapping_registry.csv) and [eligibility](reports/simulator_eligibility.csv). No supervised panel has been produced.
