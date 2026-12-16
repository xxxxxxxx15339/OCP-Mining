# Phase 7 • Constrained inverse design

The real-material problem is **BLOCKED BY DATA**. This design deliberately separates two response functions. The historical association has no intervention validation. The synthetic response is defined by construction in dimensionless coordinates and never calls the historical model.

## Real formulation

For independently verified recovered product masses mᵢ and a common concentration basis, xᵢ = mᵢ / Σmᵢ. Conservation then permits qⱼ = Σᵢ xᵢ Qᵢⱼ for a compatible conserved component j. This equation does not authorize using feed proportions after unknown recovery. Upstream feed, product and waste balances, assays, allowable routes, capacity, moisture and yield must be supplied jointly. A signed and validated transformation model is required before any washed path is used.

Minimize documented compatible total cost over feasible decisions, subject to availability, capacity, hard client bounds, an explicit Cs criterion and support for the entire candidate uncertainty set. A target with tolerance ε means [target−ε, target+ε]. An upper limit has no implied lower bound. Enforce soft constraints as reported preferences only when defined and never weaken a hard bound. Costs require matching currency, route, client, date and quantity basis with unique components. Multiplying Cs by a guessed price or adding an already included cost is forbidden. Profile composition alone does not determine the economic denominator.

A unique reverse map need not exist. Linear combination, affine response and proportional cost permit linear programming. Verified discrete lot activations or fixed charges would justify mixed-integer formulations. A validated nonlinear response can require nonlinear or global optimization and independent optimality checks. There is no verified discrete or nonlinear industrial problem to solve today. Sweep the target as an epsilon constraint to expose cost trade-offs without inventing objective weights.

## Artificial benchmark only

A, B and C have neutral attribute vectors (0,0), (1,0) and (0,1). The candidate is a convex combination. Define u=x_B, v=x_C, abstract response h=1−0.5u−v and artificial unit costs (1,3,4). Hence C=1+2u+3v. All coefficients are synthetic test data. The benchmark imposes 0.2≤u≤0.8, 0.1≤v≤0.7, x_B+x_C≤0.9, bounds on each share and a stipulated joint model domain 0≤u,v≤1, 2u+v≤1.4. These values have no units or connection to OCP materials or economics.

With h≤0.6, feasibility requires 0.5u+v≥0.4. Therefore C≥2.2+0.5u≥2.3. At u=0.2 and v=0.3 all constraints hold and this lower bound is attained. Two different profiles can have identical h. The least expensive depends on the supplied costs.

For box uncertainty use nonnegative shares and attribute radii rⱼ(x)=Σᵢ xᵢ dᵢⱼ + measurementⱼ + transformationⱼ. For any required upper halfspace aᵀq≤b, enforce aᵀQᵀx+|a|ᵀr(x)≤b. Negate lower bounds before applying the same rule. Add model error to both response sides. Minimize worst-case cost using the upper route prices. This is exact for the defined independent box, with no estimated probabilities. The benchmark distinguishes nominal infeasibility, loss of robustness and domain rejection. Unknown requirements return BLOCKED BY DATA. Infeasibility is never repaired by dropping hard constraints from the answer.

Use SciPy HiGHS for the LP. Independently recompute all shares, bounds, domain, corner responses and costs without relying on the solver's constraint residuals. Cross-check against enumeration on the 0.01-share lattice for chosen aligned cases. A grid alone cannot certify continuous infeasibility or general optimality. The analytic bound provides a separate check. Report only CONDITIONALLY FEASIBLE for successful synthetic cases. VERIFIED FEASIBLE is reserved for future fully substantiated applications.
