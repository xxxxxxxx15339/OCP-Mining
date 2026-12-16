# Local dependency graph
Each column reads its own cells. The two cases are parallel, with no selector or references across columns.

~~~mermaid
flowchart LR
 R["Rows 2,3,4 + constants"] --> A["A"]
 C5["Case 1 C5"] --> C6["C6 nested IF"]
 C6 --> S["Selected sulfate"]
 B6["Contractuelle B6 direct"] --> S
 S --> B["B"]
 D["Rows 7,8 and 98/96"] --> B
 A --> N["Sum"]
 B --> N
 N --> G["Row 10 divided by yield"]
 Y["Row 9"] --> G
~~~
B5 has no outgoing dependency. No historical sheet feeds this graph.

## Verification dependencies
Scenario B requires E1, E4, E15, S, d, k and η. C replaces S with E3. Row 8 is always explicit. The contractual column does not require E3. The added continuous partials for d and k are −B/(ηd) and −B/(ηk), with other coordinates fixed. E3 is checked on both sides and at each discontinuity. The derivative ledger preserves the original five keys at each of three points and adds the two new keys at each point.

Historical eligibility intersects source evidence per client-month. Compatible canonical scale, documented meaning and basis, same source key, alignment, valid numeric values and consumed material attribution are separate gates. Planning additionally requires a known release before the assumed monthly cutoff and independence from the same outcome. Recipe scoring requires recomputability for every required input. Missing evidence cannot authorize a calculation.
