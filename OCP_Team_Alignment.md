# OCP Hackathon — Team Alignment

**15 December 2026 | Internal working document**

## 1. Where we stand

The initial challenge was to predict specific consumption (CS) from the chemical composition of phosphate rock, identify the attributes associated with consumption and compare different rock profiles.

Following today's discussions, the scope is broader: **rock profiling is a subproblem of an end-to-end supply chain optimization problem.** The ultimate objective is to determine what phosphate to produce, how to produce it and how to allocate it to clients while satisfying their requirements and minimizing operational costs.

The predictive model is therefore not the final product. It is a tool that allows us to evaluate the downstream industrial performance of candidate rock profiles before selecting a manufacturing recipe.

## 2. What we accomplished today

- Explored the two datasets and analyzed the relationship between chemical attributes and monthly CS.
- Worked on two separate predictive modeling approaches. The mathematical PoC documents one of them; the second model's results still need to be consolidated.
- Established a first mathematical framework for evaluating complete proposed rock profiles.
- Identified opportunities for additional feature engineering, particularly ratios and interactions between elements.
- Clarified the distinction between predicting CS, proposing desirable profiles and selecting the optimal industrial recipe.

### Main findings from the data

- Chemical measurements are available at sample or shipment level, but the supervised CS target is available at monthly level. We must not treat every sample as an independently labeled observation.
- The initial Axe 02 EDA identified 144 potentially matched client-month observations. The mathematical PoC retained 111 complete labeled observations after stricter filtering, including exclusion of the unconfirmed 2026 KPI block.
- Several strong correlations weaken when examining month-to-month changes, suggesting that temporal trends may influence the apparent relationships.
- The chemical elements will remain anonymized. Our approach must work with their recorded identifiers and scales, without assuming their molecular identities.
- The two axes should remain separate until their KPI scales and material correspondence are established.

The current PoC achieved a rolling MAE of **0.03842**, versus **0.04440** for the recent client-average baseline, a 13.5% reduction. However, the last available CS baseline achieved **0.01989**. The current model is useful because it can distinguish proposed compositions, but these results do not yet establish reliable recipe ranking or performance on new clients.

## 3. Revised predictive objective: client-independent rock profiling

We should learn the relationship between rock composition and CS rather than build a system that depends on the identity or consumption history of an existing client.

The intended predictive interface is:

`Complete chemical profile → Estimated CS + reliability assessment`

Existing clients provide different industrial observations from which we can learn. Client identity should be used for data analysis, material alignment and validation, not as a required input to the final model. A new client should be able to use the system without supplying historical CS data.

The models developed today remain useful as benchmarks. The next step is to investigate a shared composition-based model, improve feature engineering and evaluate whether the learned relationships remain stable across time and across clients, including holding out an entire client during evaluation.

**Important limitation:** excluding client identity does not automatically eliminate client-related effects. Manufacturing conditions and recovery can influence CS, and composition may indirectly encode client differences. The model estimates expected performance under the conditions represented in the training data; transferability must be tested rather than assumed.


## 4. The actual problem: from a client request to an optimal recipe

A client may not specify all chemical attributes. They may instead provide a desired CS target or range, required values or intervals for only some elements, a requested volume and other quality constraints.

We should interpret this as a **constrained inverse design problem**. There can be multiple complete compositions satisfying the same request. Our objective is to identify suitable candidates and then select those that can be produced most efficiently by the supply chain.

```mermaid
flowchart TD
    A[Client requirements: CS, partial composition, volume] --> B[Generate feasible candidate profiles]
    B --> C[Predict CS and assess reliability]
    C --> D[Retain or rank suitable profiles]
    D --> E[Supply chain and recipe optimization]
    F[Mines, layers, treatments, stocks, costs and capacities] --> E
    E --> G[Recommended profiles, recipes, flows and costs]
    E -->|Feasibility feedback| B
```

### Three interconnected components

| Component | Question answered | Expected output |
|---|---|---|
| Forward prediction | What CS is expected for this complete profile? | CS estimate and reliability assessment |
| Inverse rock profiling | Which complete profiles satisfy the requested CS and partial specifications? | Candidate profiles for comparison |
| Supply chain optimization | Which of those profiles can we produce at the lowest feasible cost? | Manufacturing recipes, treatment routes, quantities and allocation |

Candidate profiles should come from historically supported compositions or physically feasible blends and treatment outputs, rather than independently adjusting every element within its observed range. Historical ranges alone do not guarantee joint chemical or industrial feasibility.

**Example (illustrative):** a client requests 10,000 tonnes, specifies intervals for E1 and E4, and sets a maximum CS. Other attributes remain open. Several profiles may satisfy these requirements. The system evaluates their predicted CS, checks whether the mine can actually produce them, and chooses the most economical feasible option. The lowest predicted CS is not necessarily the best global decision.

## 5. End-to-end supply chain optimization

We represent the industrial chain as a configurable network:

`Gisement → Extraction → Screening / Treatment → Blending / Storage → Transport → Client`

The optimizer should determine:

- Which mines or geological layers to exploit and in what quantities.
- Which treatment routes and blending recipes to use.
- How to allocate available products to clients while respecting demand, quality, capacities, inventories and logistics.
- Which feasible plan minimizes cost while satisfying the requested industrial performance.

For the first prototype, we propose minimizing upstream production and logistics costs subject to client CS, quality and volume constraints. A second objective mode can include downstream reagent costs once the KPI units, production quantities and cost basis are established.

A linear or mixed-integer optimization model is a practical starting point when using fixed admissible recipes, known yields and fixed profile scores. Variable mixing at shared stocks and nonlinear prediction models may require additional approximations or a more general solver. The candidate generation and optimization stages must exchange feasibility information so that the final plan is physically achievable.

## 6. Data availability and scope of the prototype

| Component | Current status |
|---|---|
| Delivered rock profiles and monthly CS | Real historical data available |
| Client-specific shipment information | Partially available, especially Axe 02 |
| Chemical identities | Unavailable; not a prerequisite for the statistical model |
| Geological layer profiles and resource availability | Additional operational inputs needed |
| Treatment yields and transformation parameters | Additional inputs or explicit scenario assumptions needed |
| Costs, capacities, inventories and logistics | Additional inputs or configurable scenarios needed |
| Client specifications and demand | Provided as request parameters; actual contractual limits not established |

We can build and evaluate the rock profiling component on real historical data, and demonstrate the end-to-end optimizer using clearly labeled synthetic upstream scenarios. Historical finished-product profiles must not be presented as actual geological-layer data. Synthetic scenarios should be replaceable with authorized operational data without changing the core architecture.

Any restricted operational materials must remain internal and must not be reproduced, redistributed or incorporated into a deliverable without authorization. Public-facing examples should use a generic network and explicitly distinguish assumptions from verified data.

## 7. Proposed next steps

The following workstreams can progress in parallel, using shared interfaces rather than waiting for one component to be finished before beginning another.

| Workstream | Immediate deliverable |
|---|---|
| Rock profiling & ML | Consolidate both current models, develop a composition-only baseline, improve features and evaluate temporal and unseen-client generalization |
| Inverse profile design | Define the request format, candidate generation, feasibility and CS-based filtering |
| Supply chain & optimization | Define the network, resource and treatment parameters, cost objective and first constrained recipe optimizer |
| Integration & demonstration | Connect the modules, create transparent scenarios and compare alternative plans on cost, CS, quality and volume |

The first integrated demonstration should take a client request, evaluate multiple feasible compositions and return a recommended manufacturing and delivery plan. It should also show why alternatives were rejected, and what changes if a capacity, demand or quality constraint changes.

## 8. What success should look like

- A model that evaluates complete rock profiles without requiring a known client identity.
- A mechanism that handles partial chemical specifications and proposes several suitable complete profiles.
- An optimizer that selects operationally feasible recipes rather than merely recommending the lowest predicted CS.
- A comparison against simple predictive and cost-only planning baselines, with uncertainty and limitations made explicit.

The immediate priority is to establish the interfaces between prediction, candidate design and supply chain optimization. We should not wait for a perfect predictive model before prototyping the optimization layer, but we must not present predicted savings or hypothetical feasibility as validated industrial results.

**In one sentence:** transform client requirements into feasible rock profiles and translate those profiles into cost-effective mining, treatment, blending and delivery decisions, using a generalizable CS model to connect upstream choices with downstream performance.

---
