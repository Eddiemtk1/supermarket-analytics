import heapq
from collections import defaultdict, deque
from itertools import combinations
from typing import Any, Dict, List, Tuple


class TopKHeap:
    """Explicit bounded min-heap of size k for O(N log k) Top-k extraction."""

    def __init__(self, k: int) -> None:
        if k <= 0:
            raise ValueError("k must be a positive integer.")
        self.k = k
        self._heap: List[Tuple[float, Any]] = []

    def push(self, score: float, item: Any) -> None:
        entry = (score, item)
        if len(self._heap) < self.k:
            heapq.heappush(self._heap, entry)
        elif score > self._heap[0][0]:
            heapq.heapreplace(self._heap, entry)

    def get_sorted(self) -> List[Tuple[Any, float]]:
        return [
            (item, score)
            for score, item in sorted(self._heap, key=lambda x: (-x[0], x[1]))
        ]


class ItemCoOccurrenceGraph:
    """Weighted undirected adjacency-list graph for basket co-occurrence and Lift."""

    def __init__(self) -> None:
        self.adj: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.item_basket_counts: Dict[str, int] = defaultdict(int)
        self.total_baskets: int = 0

    def build_from_baskets(self, baskets: List[List[str]]) -> None:
        """Build graph from baskets. Time: O(B * m^2), Space: O(V + E)."""
        self.adj.clear()
        self.item_basket_counts.clear()
        self.total_baskets = len(baskets)

        for basket in baskets:
            unique_items = sorted(set(basket))
            for item in unique_items:
                self.item_basket_counts[item] += 1
            for u, v in combinations(unique_items, 2):
                self.adj[u][v] += 1
                self.adj[v][u] += 1

    @property
    def num_nodes(self) -> int:
        return len(self.item_basket_counts)

    @property
    def num_edges(self) -> int:
        return sum(len(nbrs) for nbrs in self.adj.values()) // 2

    def compute_lift(self, item_a: str, item_b: str) -> float:
        """Lift(A, B) = P(A and B) / (P(A) * P(B))."""
        if self.total_baskets == 0:
            return 0.0
        co = self.adj.get(item_a, {}).get(item_b, 0)
        count_a = self.item_basket_counts.get(item_a, 0)
        count_b = self.item_basket_counts.get(item_b, 0)
        if co == 0 or count_a == 0 or count_b == 0:
            return 0.0
        return (co * self.total_baskets) / (count_a * count_b)

    def recommend_by_count(self, item: str, k: int = 5) -> List[Dict[str, Any]]:
        """Top-k co-occurring items by raw basket count using TopKHeap. O(deg(v) log k)."""
        key = item.strip().lower()
        if key not in self.adj:
            return []
        heap = TopKHeap(k)
        for nbr, count in self.adj[key].items():
            heap.push(float(count), nbr)
        return [
            {
                "item": nbr,
                "co_baskets": int(count),
                "lift": round(self.compute_lift(key, nbr), 3),
            }
            for nbr, count in heap.get_sorted()
        ]

    def recommend_by_lift(
        self, item: str, k: int = 5, min_co_baskets: int = 10
    ) -> List[Dict[str, Any]]:
        """Top-k affinities ranked by Lift with minimum-support filtering. O(deg(v) log k)."""
        key = item.strip().lower()
        if key not in self.adj:
            return []
        heap = TopKHeap(k)
        for nbr, count in self.adj[key].items():
            if count >= min_co_baskets:
                heap.push(self.compute_lift(key, nbr), nbr)
        return [
            {
                "item": nbr,
                "co_baskets": self.adj[key][nbr],
                "lift": round(lift, 3),
            }
            for nbr, lift in heap.get_sorted()
        ]

    def top_k_pairs(self, k: int = 10) -> List[Tuple[str, str, int]]:
        """Global Top-k co-occurring pairs using TopKHeap. O(E log k)."""
        heap = TopKHeap(k)
        for u, nbrs in self.adj.items():
            for v, weight in nbrs.items():
                if u < v:
                    heap.push(float(weight), (u, v))
        return [(pair[0], pair[1], int(score)) for pair, score in heap.get_sorted()]

    def bfs_related_items(self, start_item: str, max_depth: int = 2) -> Dict[int, List[str]]:
        """Breadth-First Search up to max_depth hops. Time: O(V + E)."""
        key = start_item.strip().lower()
        if key not in self.adj:
            return {}
        visited = {key}
        queue = deque([(key, 0)])
        levels: Dict[int, List[str]] = defaultdict(list)

        while queue:
            node, depth = queue.popleft()
            if depth >= max_depth:
                continue
            for neighbour in sorted(self.adj[node]):
                if neighbour not in visited:
                    visited.add(neighbour)
                    levels[depth + 1].append(neighbour)
                    queue.append((neighbour, depth + 1))
        return dict(levels)