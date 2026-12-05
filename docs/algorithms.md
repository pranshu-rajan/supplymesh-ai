# SupplyMesh AI — Optimization & Inventory Algorithms Reference

This document details the exact mathematical formulations, solvers, heuristics, constraints, and fallback behavior implemented in SupplyMesh AI.

---

## 1. Shortest-Path Routing (Dijkstra & A*)

**Source**: [`backend/app/optimization/shortest_path.py`](../backend/app/optimization/shortest_path.py)

### 1.1 Graph Construction & Road Blockage Simulation
- Nodes carry geographic coordinates `(latitude, longitude)`.
- When explicit edges are supplied (`custom_road_graph`), edge weights use positive road distances in km (falling back to geodesic Haversine distance when individual edge weights are omitted).
- When no road graph edges are supplied, `build_adjacency_list` builds an undirected geodesic fallback mesh (`geodesic_demo_fallback`).
- Any edges listed in `blocked_edges` are excluded from the adjacency list before pathfinding to model road closures and corridor disruptions.

### 1.2 Dijkstra (`dijkstra_shortest_path`)
- Uses a binary min-heap (`heapq`) prioritizing cumulative path cost $g(n)$.
- **Time Complexity**: $\mathcal{O}((V + E) \log V)$
- **Space Complexity**: $\mathcal{O}(V + E)$
- Tracks `nodes_explored` so users can directly compare search expansion against A*.

### 1.3 A* Search (`astar_shortest_path`)
- Uses $f(n) = g(n) + h(n)$ where $h(n) = \text{haversine\_km}(n, \text{goal})$ (Earth radius $R = 6371.0\,\text{km}$).
- Because great-circle Haversine distance never overestimates actual surface travel distance, $h(n)$ is **admissible** (and consistent on metric road graphs), guaranteeing an optimal path while exploring fewer nodes toward the destination.

---

## 2. Vehicle Routing Problem (CVRP / VRPTW)

**Source**: [`backend/app/optimization/vehicle_routing.py`](../backend/app/optimization/vehicle_routing.py)

SupplyMesh AI computes a side-by-side baseline comparison on every route optimization request:

### 2.1 Nearest-Neighbor Greedy Baseline (`nearest_neighbor_vrp`)
- Iteratively assigns each remaining vehicle to the nearest unvisited feasible stop within its remaining payload capacity (`capacity_kg`).
- Serves as an interpretable fast baseline for distance, fuel, cost, and vehicle count comparisons.

### 2.2 Google OR-Tools CVRP / VRPTW Solver (`solve_ortools_vrp`)
- **Arc Cost**: Distance matrix built via Haversine distance (default `road_factor=1.0`, blocked pairs penalized at `100000.0` km), converted to integer meters (`int(round(dist_km * 1000))`) for exact arc evaluation.
- **Capacity Dimension**: Payload demands and vehicle capacities scaled by `10` (0.1 kg precision) via `AddDimensionWithVehicleCapacity`.
- **Pre-solve Feasibility Checks**: Immediately returns `solver_status="infeasible"` if `sum(demand_kg) > sum(capacity_kg)` or any single stop exceeds the maximum available vehicle capacity.
- **Time Dimension (Optional VRPTW)**: Uses `avg_speed_kmh=50.0`, per-stop `service_time_min=10` (default), slack limit `60` min, and `max_route_duration_min=720`, enforcing `[time_window_start_min, time_window_end_min]` cumul bounds when `use_time_windows=True`.
- **Search Strategy**:
  - First solution: `FirstSolutionStrategy.PATH_CHEAPEST_ARC`
  - Metaheuristic: `LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH`
  - Default solver time budget: `time_limit_seconds=5`

---

## 3. Warehouse Allocation Optimization (Greedy vs SciPy HiGHS MILP)

**Source**: [`backend/app/optimization/warehouse_allocation.py`](../backend/app/optimization/warehouse_allocation.py)

### 3.1 Effective Unit Fulfillment Cost
For each active warehouse $i$ with capacity $\text{cap}_i = \min(\text{available\_stock}_i, \text{remaining\_capacity\_units}_i) > 0$:

$$\text{unit\_cost}_i = \text{haversine\_km}(\text{wh}_i, \text{dest}) \times \text{transport\_rate\_per\_km} + \text{handling\_cost\_per\_unit}_i$$

Default parameters: `transport_rate_per_km = 0.05`, `split_fixed_penalty = 15.0`, `unfulfilled_penalty_per_unit = 1000.0`.

### 3.2 Mixed-Integer Linear Programming Formulation (`optimize_warehouse_allocation`)
Solved via `scipy.optimize.milp` (HiGHS solver):

- **Decision Variables** ($2m + 1$ integer variables):
  - $q_i \in \{0, \dots, \text{cap}_i\}$: units allocated from warehouse $i$
  - $y_i \in \{0, 1\}$: binary indicator equal to $1$ if warehouse $i$ fulfills any units
  - $s \in \{0, \dots, Q\}$: unfulfilled shortage units for requested quantity $Q$
- **Objective**:

$$\min \sum_{i=0}^{m-1} \text{unit\_cost}_i \, q_i + \sum_{i=0}^{m-1} (\text{split\_fixed\_penalty if allow\_splitting else } 0) \, y_i + \text{unfulfilled\_penalty\_per\_unit} \cdot s$$

- **Constraints**:
  1. Demand satisfaction: $\sum_{i=0}^{m-1} q_i + s = Q$
  2. Activation linking: $q_i - \text{cap}_i \, y_i \le 0 \quad \forall i$
  3. Single-source constraint (when `allow_splitting=False`): $\sum_{i=0}^{m-1} y_i \le 1$
- **Fallback**: Falls back cleanly to `greedy_warehouse_allocation` if HiGHS returns `res.success == False`.

---

## 4. Inventory Control & Replenishment Math

**Source**: [`backend/app/services/inventory_service.py`](../backend/app/services/inventory_service.py)

- **Available Stock**: $\text{Stock on Hand} - \text{Reserved Stock}$
- **Inventory Position**: $\text{Stock on Hand} - \text{Reserved Stock} + \text{Confirmed Incoming Stock}$
- **Safety Stock** (constant lead time $L$ days, independent daily demand $\sigma_d$, service level $z$):

$$\text{Safety Stock} = z \cdot \sigma_d \cdot \sqrt{L}$$

- **Reorder Point (ROP)**:

$$\text{ROP} = (\mu_d \cdot L) + \text{Safety Stock}$$

- **Economic Order Quantity (EOQ)**:

$$\text{EOQ} = \sqrt{\frac{2 \cdot D_{\text{annual}} \cdot S}{H}}$$

All transactional mutations (`receive`, `dispatch`, `transfer`, `adjust`, order reservations) execute under row-level locks and reject any operation that would yield negative on-hand or available stock.
