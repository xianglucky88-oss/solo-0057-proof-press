"""Small Dinic max-flow used to assign binary halftone dots inside an ink zone.

Every augmenting path here is source -> paper point -> plate -> sink, so the
graph stays shallow even when the zone covers most of the sheet.
"""


class _Edge:
    __slots__ = ('to', 'rev', 'cap')

    def __init__(self, to, rev, cap):
        self.to = to
        self.rev = rev
        self.cap = cap


class Dinic:
    def __init__(self, size):
        self.graph = [[] for _ in range(size)]
        self.level = [-1] * size
        self.iterator = [0] * size

    def add_edge(self, u, v, cap):
        forward = _Edge(v, len(self.graph[v]), cap)
        backward = _Edge(u, len(self.graph[u]), 0)
        self.graph[u].append(forward)
        self.graph[v].append(backward)
        return forward

    def _bfs(self, source, sink):
        level = [-1] * len(self.graph)
        level[source] = 0
        queue = [source]
        head = 0
        while head < len(queue):
            node = queue[head]
            head += 1
            for edge in self.graph[node]:
                if edge.cap > 0 and level[edge.to] < 0:
                    level[edge.to] = level[node] + 1
                    queue.append(edge.to)
        self.level = level
        return level[sink] >= 0

    def max_flow(self, source, sink):
        total = 0
        while self._bfs(source, sink):
            iterator = [0] * len(self.graph)
            graph = self.graph
            level = self.level
            while True:
                # Iterative DFS: stack holds (node, flow pushed into it).
                node_stack = [source]
                edge_stack = []
                flow_stack = [10 ** 12]
                pushed = 0
                while node_stack:
                    node = node_stack[-1]
                    if node == sink:
                        pushed = flow_stack[-1]
                        break
                    edges = graph[node]
                    advanced = False
                    while iterator[node] < len(edges):
                        edge = edges[iterator[node]]
                        if edge.cap > 0 and level[edge.to] == level[node] + 1:
                            node_stack.append(edge.to)
                            edge_stack.append((node, iterator[node]))
                            flow_stack.append(min(flow_stack[-1], edge.cap))
                            advanced = True
                            break
                        iterator[node] += 1
                    if not advanced:
                        node_stack.pop()
                        flow_stack.pop()
                        if edge_stack:
                            parent, position = edge_stack.pop()
                            iterator[parent] = position + 1
                if not pushed:
                    break
                for node, position in edge_stack:
                    edge = graph[node][position]
                    edge.cap -= pushed
                    graph[edge.to][edge.rev].cap += pushed
                total += pushed
        return total
