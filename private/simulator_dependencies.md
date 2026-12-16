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
