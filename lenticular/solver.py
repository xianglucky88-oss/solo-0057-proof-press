"""Binary black-plate solver.

Every tolerance check reduces to an interval on the summed black weight of the
sampled paper cells (see :mod:`lenticular.proof`). Paper cells the shift leaves
empty are fixed exposed paper, so only cells covered by the shifted plate are
binary variables of the pre-registration plate.

The system is a set of weighted 0/1 sum constraints. Variables linked through
shared constraints form independent components; each component is solved with
domain propagation and depth-first branch-and-bound, trying white first so the
first complete assignment already uses few black cells.
"""
import sys

from .proof import feasible_black_weight

NODE_LIMIT = 2_000_000
_WHITE = 1
_BLACK = 2
_FREE = 3

class Infeasible(Exception):
    """Raised when no plate can satisfy both angles."""


class SolverLimit(Exception):
    """Raised when the search exceeds its node budget."""


class _UnionFind:
    def __init__(self, size):
        self.parent = list(range(size))

    def find(self, item):
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != item:
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, left, right):
        self.parent[self.find(left)] = self.find(right)


def _build(order):
    """Turn the work order into weighted constraints over plate variables."""
    width, height = order.width, order.height
    dx, dy = order.dx, order.dy
    constraints = []
    touched = set()
    for angle in order.angles:
        for cell_index, samples in enumerate(angle.samples):
            lo, hi = feasible_black_weight(order, angle, cell_index)
            if lo > hi:
                raise Infeasible(f'Target cell {cell_index} cannot be matched at any ink level.')
            terms = {}
            for sample in samples:
                # Paper cell (x, y) receives plate cell (x-dx, y-dy). Samples
                # whose plate cell left the grid are fixed exposed paper and
                # therefore always contribute zero black weight.
                px, py = sample.x - dx, sample.y - dy
                if 0 <= px < width and 0 <= py < height:  # covered cell -> plate variable
                    variable = py * width + px
                    terms[variable] = terms.get(variable, 0) + sample.w
                    touched.add(variable)
            if not terms:
                # Only the m = 0 point is attainable.
                if not lo <= 0 <= hi:
                    raise Infeasible(f'Target cell {cell_index} only sees exposed paper and fails.')
                continue
            # Variable black weight lives in [0, variable_weight]; intersect the
            # target interval with it.
            variable_weight = sum(terms.values())
            lo, hi = max(0, lo), min(variable_weight, hi)
            if lo > hi:
                raise Infeasible(f'Target cell {cell_index} cannot be matched after registration.')
            constraints.append((tuple(terms.items()), lo, hi))
    return constraints, touched


def _solve_component(local_terms, local_count, incident_degree, budget):
    """Branch-and-bound for one connected component.

    Returns the set of local indices forced black and the nodes consumed.
    """
    domain = bytearray([_FREE]) * local_count
    unassigned = set(range(local_count))
    trail = []
    forced_ones = 0
    nodes = 0
    best = None
    best_ones = frozenset()

    def assign(index, flag):
        nonlocal forced_ones
        old = domain[index]
        new = old & flag
        if new == 0:
            return False
        if new != old:
            trail.append((index, old))
            domain[index] = new
            unassigned.discard(index)
            if new == _BLACK and old == _FREE:
                forced_ones += 1
        return True

    def restore(checkpoint):
        nonlocal forced_ones
        while len(trail) > checkpoint:
            index, old = trail.pop()
            if domain[index] == _BLACK and old == _FREE:
                forced_ones -= 1
            domain[index] = old
            if old == _FREE:
                unassigned.add(index)

    def propagate():
        changed = True
        while changed:
            changed = False
            for terms, lo, hi in local_terms:
                low_sum = high_sum = 0
                for index, weight in terms:
                    value = domain[index]
                    if value & _BLACK:
                        high_sum += weight
                    if value == _BLACK:
                        low_sum += weight
                if low_sum > hi or high_sum < lo:
                    return False
                for index, weight in terms:
                    if domain[index] == _FREE:
                        if high_sum - weight < lo:       # white alone breaks the floor
                            if not assign(index, _BLACK):
                                return False
                            changed = True
                        elif low_sum + weight > hi:      # black alone breaks the ceiling
                            if not assign(index, _WHITE):
                                return False
                            changed = True
        return True

    def depth_first():
        nonlocal nodes, best, best_ones, budget
        nodes += 1
        budget -= 1
        if budget <= 0:
            raise SolverLimit('Search exceeded its node budget.')
        if best is not None and forced_ones >= best:
            return
        checkpoint = len(trail)
        if not propagate():
            restore(checkpoint)
            return
        if best is not None and forced_ones >= best:
            restore(checkpoint)
            return
        if not unassigned:
            best = forced_ones
            best_ones = frozenset(i for i in range(local_count) if domain[i] == _BLACK)
            restore(checkpoint)
            return
        choice = max(unassigned, key=incident_degree.__getitem__)
        for flag in (_WHITE, _BLACK):                     # try white first
            branch = len(trail)
            if assign(choice, flag):
                # SolverLimit propagates untouched through every recursion
                # frame; only ordinary propagation failures return normally.
                depth_first()
            restore(branch)
            if best == 0:
                break
        restore(checkpoint)

    depth_first()
    if best is None:
        raise Infeasible('Connected component has no feasible assignment.')
    return set(best_ones), nodes


def solve(order, node_limit=NODE_LIMIT):
    """Find the feasible plate with the fewest black cells."""
    constraints, touched = _build(order)
    width, height = order.width, order.height
    plate = bytearray(width * height)
    if not touched:
        return plate, {'nodes': 0, 'components': 0, 'black': 0}

    variable_index = {variable: index for index, variable in enumerate(sorted(touched))}
    plate_index = {index: variable for variable, index in variable_index.items()}
    finder = _UnionFind(len(touched))
    for terms, _, _ in constraints:
        first = variable_index[next(iter(terms))[0]]
        for variable, _ in terms:
            finder.union(first, variable_index[variable])
    groups = {}
    for variable, index in variable_index.items():
        groups.setdefault(finder.find(index), []).append(index)

    budget = node_limit
    total_nodes = 0
    largest = max((len(members) for members in groups.values()), default=0)
    sys.setrecursionlimit(max(1000, largest * 4 + 100))
    for members in groups.values():
        local = {global_index: local_index for local_index, global_index in enumerate(members)}
        component_terms = []
        degree = [0] * len(members)
        for terms, lo, hi in constraints:
            locals_ = [(local[variable_index[v]], weight) for v, weight in terms
                       if variable_index[v] in local]
            if locals_:
                component_terms.append((locals_, lo, hi))
                for local_index, _ in locals_:
                    degree[local_index] += 1
        ones, nodes = _solve_component(component_terms, len(members), degree, budget)
        budget -= nodes
        total_nodes += nodes
        for local_index in ones:
            plate[plate_index[members[local_index]]] = 1
    return plate, {'nodes': total_nodes, 'components': len(groups),
                   'black': sum(plate)}
