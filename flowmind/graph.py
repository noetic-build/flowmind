"""Directed AST call and dependency graph engine with cycle and bottleneck detection."""

from __future__ import annotations

from collections import defaultdict
from typing import Iterable


class DiGraph:
    """Pure-Python directed graph compatible with NetworkX-style AST analysis.

    Supports node/edge attributes, fan-in/fan-out degrees, Tarjan strongly
    connected components, cycle enumeration, and Mermaid flowchart generation.
    """

    def __init__(self) -> None:
        self._nodes: dict[str, dict] = {}
        self._adj: dict[str, dict[str, dict]] = defaultdict(dict)
        self._pred: dict[str, dict[str, dict]] = defaultdict(dict)

    def add_node(self, node: str, **attrs) -> None:
        if node not in self._nodes:
            self._nodes[node] = {}
        self._nodes[node].update(attrs)
        _ = self._adj[node]
        _ = self._pred[node]

    def add_edge(self, u: str, v: str, **attrs) -> None:
        self.add_node(u)
        self.add_node(v)
        if v not in self._adj[u]:
            self._adj[u][v] = {}
        self._adj[u][v].update(attrs)
        self._pred[v][u] = self._adj[u][v]

    @property
    def nodes(self) -> list[str]:
        return list(self._nodes.keys())

    @property
    def edges(self) -> list[tuple[str, str]]:
        return [(u, v) for u, nbrs in self._adj.items() for v in nbrs]

    def in_degree(self, node: str) -> int:
        return len(self._pred.get(node, {}))

    def out_degree(self, node: str) -> int:
        return len(self._adj.get(node, {}))

    def successors(self, node: str) -> list[str]:
        return list(self._adj.get(node, {}).keys())

    def predecessors(self, node: str) -> list[str]:
        return list(self._pred.get(node, {}).keys())

    def strongly_connected_components(self) -> list[list[str]]:
        """Tarjan's algorithm for strongly connected components."""
        index_counter = 0
        indices: dict[str, int] = {}
        lowlink: dict[str, int] = {}
        stack: list[str] = []
        on_stack: set[str] = set()
        sccs: list[list[str]] = []

        def strongconnect(node: str) -> None:
            nonlocal index_counter
            indices[node] = index_counter
            lowlink[node] = index_counter
            index_counter += 1
            stack.append(node)
            on_stack.add(node)

            for nbr in self._adj.get(node, {}):
                if nbr not in indices:
                    strongconnect(nbr)
                    lowlink[node] = min(lowlink[node], lowlink[nbr])
                elif nbr in on_stack:
                    lowlink[node] = min(lowlink[node], indices[nbr])

            if lowlink[node] == indices[node]:
                comp: list[str] = []
                while True:
                    w = stack.pop()
                    on_stack.remove(w)
                    comp.append(w)
                    if w == node:
                        break
                sccs.append(comp)

        for n in sorted(self._nodes):
            if n not in indices:
                strongconnect(n)
        return sccs

    def _enumerate_scc_cycles(self, scc: list[str], cycles: list[list[str]], max_cycles: int) -> None:
        scc_set = set(scc)
        for start in sorted(scc):
            if len(cycles) >= max_cycles:
                return
            blocked: set[str] = set()
            block_map: dict[str, set[str]] = defaultdict(set)
            path: list[str] = []

            def unblock(u: str) -> None:
                stack = [u]
                while stack:
                    curr = stack.pop()
                    if curr in blocked:
                        blocked.remove(curr)
                        stack.extend(block_map[curr])
                        block_map[curr].clear()

            def circuit(v: str) -> bool:
                if len(cycles) >= max_cycles:
                    return False
                found = False
                path.append(v)
                blocked.add(v)
                for w in sorted(self._adj.get(v, {})):
                    if w not in scc_set or w < start:
                        continue
                    if w == start:
                        cycles.append(list(path))
                        found = True
                    elif w not in blocked and circuit(w):
                        found = True
                if found:
                    unblock(v)
                else:
                    for w in self._adj.get(v, {}):
                        if w in scc_set and w >= start:
                            block_map[w].add(v)
                path.pop()
                return found

            circuit(start)
            scc_set.remove(start)

    def simple_cycles(self, max_cycles: int = 50) -> list[list[str]]:
        """Find elementary directed cycles using Johnson's algorithm (bounded)."""
        cycles = [[u] for u in sorted(self._nodes) if u in self._adj.get(u, {})][:max_cycles]
        if len(cycles) >= max_cycles:
            return cycles

        for scc in [c for c in self.strongly_connected_components() if len(c) > 1]:
            self._enumerate_scc_cycles(scc, cycles, max_cycles)
            if len(cycles) >= max_cycles:
                return cycles
        return cycles

    def instability(self, node: str) -> float:
        """Robert C. Martin package instability I = Ce / (Ca + Ce)."""
        ca = self.in_degree(node)
        ce = self.out_degree(node)
        total = ca + ce
        return round(ce / total, 4) if total > 0 else 0.0

    def _accumulate_brandes_source(self, s: str, nodes: list[str], cb: dict[str, float]) -> None:
        stack: list[str] = []
        pred: dict[str, list[str]] = {w: [] for w in nodes}
        sigma: dict[str, float] = {w: 0.0 for w in nodes}
        sigma[s] = 1.0
        dist: dict[str, int] = {w: -1 for w in nodes}
        dist[s] = 0
        queue: list[str] = [s]
        q_idx = 0
        while q_idx < len(queue):
            v = queue[q_idx]
            q_idx += 1
            stack.append(v)
            for w in self._adj.get(v, {}):
                if dist[w] < 0:
                    queue.append(w)
                    dist[w] = dist[v] + 1
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]
                    pred[w].append(v)

        delta: dict[str, float] = {w: 0.0 for w in nodes}
        while stack:
            w = stack.pop()
            for v in pred[w]:
                if sigma[w] > 0:
                    delta[v] += (sigma[v] / sigma[w]) * (1.0 + delta[w])
            if w != s:
                cb[w] += delta[w]

    def betweenness_centrality(self, normalized: bool = True) -> dict[str, float]:
        """Brandes' exact shortest-path betweenness centrality algorithm O(|V||E|)."""
        nodes = list(self._nodes.keys())
        cb: dict[str, float] = {v: 0.0 for v in nodes}
        n = len(nodes)
        if n <= 2:
            return cb
        for s in nodes:
            self._accumulate_brandes_source(s, nodes, cb)
        scale = (1.0 / ((n - 1) * (n - 2))) if normalized else 1.0
        return {v: round(cb[v] * scale, 6) for v in cb}

    def pagerank(
        self, damping: float = 0.85, max_iter: int = 100, tol: float = 1e-6
    ) -> dict[str, float]:
        """Power-iteration PageRank over the directed dependency graph."""
        nodes = list(self._nodes.keys())
        n = len(nodes)
        if n == 0:
            return {}
        rank = {v: 1.0 / n for v in nodes}
        teleport = (1.0 - damping) / n

        for _ in range(max_iter):
            dangling_sum = sum(rank[v] for v in nodes if self.out_degree(v) == 0)
            new_rank: dict[str, float] = {}
            diff = 0.0
            for v in nodes:
                in_sum = sum(
                    rank[u] / self.out_degree(u)
                    for u in self._pred.get(v, {})
                    if self.out_degree(u) > 0
                )
                r = teleport + damping * (in_sum + dangling_sum / n)
                new_rank[v] = r
                diff += abs(r - rank[v])
            rank = new_rank
            if diff < tol:
                break

        return {v: round(val, 6) for v, val in rank.items()}

    def bottlenecks(self, top_n: int = 5) -> list[tuple[str, int, int, float]]:
        """Rank nodes using scale-invariant Brandes betweenness, normalized PageRank, and degree ratio."""
        bc = self.betweenness_centrality(normalized=True)
        pr = self.pagerank()
        n_nodes = max(1, len(self._nodes))
        max_deg = max(1, n_nodes - 1)
        scored: list[tuple[str, int, int, float]] = []
        for n in self._nodes:
            fi = self.in_degree(n)
            fo = self.out_degree(n)
            rel_pr = min(1.0, (pr.get(n, 0.0) * n_nodes) / 3.0)
            deg_ratio = (fi + fo) / (2.0 * max_deg)
            score = round(100.0 * (0.45 * bc.get(n, 0.0) + 0.30 * rel_pr + 0.25 * deg_ratio), 4)
            scored.append((n, fi, fo, score))
        scored.sort(key=lambda item: (-item[3], item[0]))
        return scored[:top_n]

    def to_mermaid(self, max_edges: int = 40) -> str:
        """Render the directed graph as a valid Mermaid flowchart."""
        lines = ["flowchart LR"]
        node_ids: dict[str, str] = {}

        def nid(name: str) -> str:
            if name not in node_ids:
                safe = "".join(c if c.isalnum() else "_" for c in name)
                node_ids[name] = f"n_{len(node_ids)}_{safe[:24]}"
            return node_ids[name]

        edges = sorted(self.edges)[:max_edges]
        if not edges:
            for n in sorted(self._nodes)[:15]:
                lines.append(f'  {nid(n)}["{n}"]')
            return "\n".join(lines)

        emitted_nodes: set[str] = set()
        for u, v in edges:
            uid, vid = nid(u), nid(v)
            if u not in emitted_nodes:
                lines.append(f'  {uid}["{u}"]')
                emitted_nodes.add(u)
            if v not in emitted_nodes:
                lines.append(f'  {vid}["{v}"]')
                emitted_nodes.add(v)
            lines.append(f"  {uid} --> {vid}")
        return "\n".join(lines)


def build_subgraph(graph: DiGraph, nodes: Iterable[str]) -> DiGraph:
    allowed = set(nodes)
    sub = DiGraph()
    for n in allowed:
        if n in graph._nodes:
            sub.add_node(n, **graph._nodes[n])
    for u, v in graph.edges:
        if u in allowed and v in allowed:
            sub.add_edge(u, v)
    return sub
