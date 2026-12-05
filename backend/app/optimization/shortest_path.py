"""Shortest-path algorithms (Dijkstra & A*) with road-blockage simulation support."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class GeoNode:
    node_id: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class ShortestPathResult:
    algorithm: str
    found: bool
    path: list[str]
    total_distance_km: float | None
    nodes_explored: int
    distance_source: str
    blocked_edges_applied: list[tuple[str, str]]
    message: str


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Geodesic distance in kilometers (admissible heuristic for A* on road graphs)."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def build_adjacency_list(
    nodes: dict[str, GeoNode],
    edges: list[tuple[str, str, float | None]],
    *,
    bidirectional: bool = True,
    blocked_edges: set[tuple[str, str]] | None = None,
) -> tuple[dict[str, list[tuple[str, float]]], str]:
    """Build adjacency list from explicit edges or fallback fully-connected geodesic mesh."""
    blocked = blocked_edges or set()
    adj: dict[str, list[tuple[str, float]]] = {nid: [] for nid in nodes}
    used_geodesic = False

    if edges:
        for u, v, weight in edges:
            if u not in nodes or v not in nodes:
                continue
            if (u, v) in blocked or (bidirectional and (v, u) in blocked):
                continue
            if weight is None:
                used_geodesic = True
                w = haversine_km(
                    nodes[u].latitude, nodes[u].longitude, nodes[v].latitude, nodes[v].longitude
                )
            else:
                w = max(0.0, float(weight))
            adj[u].append((v, w))
            if bidirectional:
                adj[v].append((u, w))
        source = "geodesic_demo_fallback" if used_geodesic else "custom_road_graph"
        return adj, source

    # Fallback demo geodesic mesh when no road graph edges are provided
    node_ids = list(nodes.keys())
    for i, u in enumerate(node_ids):
        for v in node_ids[i + 1 :]:
            if (u, v) in blocked or (v, u) in blocked:
                continue
            w = haversine_km(
                nodes[u].latitude, nodes[u].longitude, nodes[v].latitude, nodes[v].longitude
            )
            adj[u].append((v, w))
            adj[v].append((u, w))
    return adj, "geodesic_demo_fallback"


def dijkstra_shortest_path(
    adj: dict[str, list[tuple[str, float]]],
    start: str,
    goal: str,
    *,
    distance_source: str = "custom_road_graph",
    blocked_edges: list[tuple[str, str]] | None = None,
) -> ShortestPathResult:
    """Compute shortest path using Dijkstra's algorithm with a binary min-heap.

    Time Complexity: O((V + E) log V)
    Space Complexity: O(V + E)
    """
    if start not in adj or goal not in adj:
        return ShortestPathResult(
            algorithm="dijkstra",
            found=False,
            path=[],
            total_distance_km=None,
            nodes_explored=0,
            distance_source=distance_source,
            blocked_edges_applied=blocked_edges or [],
            message="Start or goal node not present in graph.",
        )

    dist: dict[str, float] = {start: 0.0}
    prev: dict[str, str | None] = {start: None}
    heap: list[tuple[float, str]] = [(0.0, start)]
    visited: set[str] = set()
    explored = 0

    while heap:
        curr_dist, u = heapq.heappop(heap)
        if u in visited:
            continue
        visited.add(u)
        explored += 1
        if u == goal:
            break

        for v, weight in adj.get(u, []):
            if v in visited:
                continue
            cand = curr_dist + weight
            if cand < dist.get(v, float("inf")):
                dist[v] = cand
                prev[v] = u
                heapq.heappush(heap, (cand, v))

    if goal not in dist:
        return ShortestPathResult(
            algorithm="dijkstra",
            found=False,
            path=[],
            total_distance_km=None,
            nodes_explored=explored,
            distance_source=distance_source,
            blocked_edges_applied=blocked_edges or [],
            message="No feasible path exists between origin and destination.",
        )

    path: list[str] = []
    cur: str | None = goal
    while cur is not None:
        path.append(cur)
        cur = prev.get(cur)
    path.reverse()

    return ShortestPathResult(
        algorithm="dijkstra",
        found=True,
        path=path,
        total_distance_km=round(dist[goal], 2),
        nodes_explored=explored,
        distance_source=distance_source,
        blocked_edges_applied=blocked_edges or [],
        message="Optimal shortest path found via Dijkstra.",
    )


def astar_shortest_path(
    adj: dict[str, list[tuple[str, float]]],
    nodes: dict[str, GeoNode],
    start: str,
    goal: str,
    *,
    distance_source: str = "custom_road_graph",
    blocked_edges: list[tuple[str, str]] | None = None,
) -> ShortestPathResult:
    """Compute shortest path using A* with an admissible Haversine geodesic heuristic.

    Time Complexity: O((V + E) log V) worst-case; prunes search space toward goal.
    Space Complexity: O(V + E)
    """
    if start not in adj or goal not in adj or start not in nodes or goal not in nodes:
        return ShortestPathResult(
            algorithm="astar",
            found=False,
            path=[],
            total_distance_km=None,
            nodes_explored=0,
            distance_source=distance_source,
            blocked_edges_applied=blocked_edges or [],
            message="Start or goal node not present in graph.",
        )

    goal_node = nodes[goal]

    def heuristic(nid: str) -> float:
        n = nodes[nid]
        return haversine_km(n.latitude, n.longitude, goal_node.latitude, goal_node.longitude)

    g_score: dict[str, float] = {start: 0.0}
    prev: dict[str, str | None] = {start: None}
    heap: list[tuple[float, str]] = [(heuristic(start), start)]
    closed: set[str] = set()
    explored = 0

    while heap:
        _, u = heapq.heappop(heap)
        if u in closed:
            continue
        closed.add(u)
        explored += 1
        if u == goal:
            break

        for v, weight in adj.get(u, []):
            if v in closed:
                continue
            tentative_g = g_score[u] + weight
            if tentative_g < g_score.get(v, float("inf")):
                g_score[v] = tentative_g
                prev[v] = u
                f_score = tentative_g + heuristic(v)
                heapq.heappush(heap, (f_score, v))

    if goal not in g_score:
        return ShortestPathResult(
            algorithm="astar",
            found=False,
            path=[],
            total_distance_km=None,
            nodes_explored=explored,
            distance_source=distance_source,
            blocked_edges_applied=blocked_edges or [],
            message="No feasible path exists between origin and destination.",
        )

    path: list[str] = []
    cur: str | None = goal
    while cur is not None:
        path.append(cur)
        cur = prev.get(cur)
    path.reverse()

    return ShortestPathResult(
        algorithm="astar",
        found=True,
        path=path,
        total_distance_km=round(g_score[goal], 2),
        nodes_explored=explored,
        distance_source=distance_source,
        blocked_edges_applied=blocked_edges or [],
        message="Optimal shortest path found via A*.",
    )
