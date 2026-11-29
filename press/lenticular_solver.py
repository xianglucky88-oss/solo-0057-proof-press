"""Exact solver for the minimum-ink binary black plate.

Both viewing angles must clear every per-cell channel tolerance at once, so
each target cell becomes a linear weighted-sum interval over binary plate
variables:

    lo <= sum(weight_i * x_i) <= hi,   x_i in {0, 1}

and the press wants the fewest black cells (fewest ``x_i = 1``). The problem
is a small pseudo-boolean linear program solved without third-party libraries.

Two structural facts keep the exact search fast:

* A sampling position only ever touches target cells inside its 3×3 window,
  so the constraint/variable graph splits into small connected components.
  Each component is optimised independently and the global minimum is the sum
  of the component minima.
* Inside a component, fixed-point propagation forces a position to ink or
  paper whenever a target interval leaves no alternative, and a depth-first
  branch-and-bound proves the minimum ink-cell count.
"""

# Each search node is cheap, but pathological orders can explore deeply.
RECURSION_LIMIT = 100000


class Infeasible(Exception):
    """Raised internally when propagation proves a branch impossible."""


def _check(domains, constraints, touching, constraint_id, queue):
    """Recompute one constraint, forcing variables when only one value works."""
    constraint = constraints[constraint_id]
    fixed_ink = free_weight = 0
    free_terms = []
    for variable, weight in constraint['terms']:
        domain = domains[variable]
        if domain == 1:
            fixed_ink += weight
        elif domain == -1:
            free_weight += weight
            free_terms.append((variable, weight))
    minimum_ink = max(0, constraint['lo'] - fixed_ink)
    maximum_ink = min(free_weight, constraint['hi'] - fixed_ink)
    if minimum_ink > maximum_ink:
        raise Infeasible('Interval cannot be met by the free positions.')
    for variable, weight in free_terms:
        if domains[variable] != -1:
            continue
        # Ink here alone would overflow the upper bound.
        if fixed_ink + weight > constraint['hi']:
            domains[variable] = 0
            queue.append(variable)
        # Even without this position every other free cell must be ink.
        elif minimum_ink > free_weight - weight:
            domains[variable] = 1
            queue.append(variable)


def _propagate(domains, constraints, touching, queue):
    """Fix every assignment forced by the interval constraints in place.

    A constraint is re-checked whenever one of its variables changes; each
    constraint spans at most five positions, so repeated checks stay cheap.
    """
    while queue:
        variable = queue.pop()
        for constraint_id in touching[variable]:
            _check(domains, constraints, touching, constraint_id, queue)


def _select(domains, touching, constraints):
    """Pick the free variable most tightly coupled to narrow constraints."""
    best = None
    best_key = None
    for variable, domain in enumerate(domains):
        if domain != -1:
            continue
        width_sum = weight_sum = 0
        for constraint_id in touching[variable]:
            constraint = constraints[constraint_id]
            width_sum += constraint['hi'] - constraint['lo']
            weight_sum += sum(weight for v, weight in constraint['terms']
                              if v == variable)
        key = (-width_sum, weight_sum, -variable)
        if best_key is None or key > best_key:
            best_key, best = key, variable
    return best


def _feasible(domains, constraints, touching, budget):
    """Return a complete assignment within ``budget`` ink cells, or None."""
    if domains.count(1) > budget:
        return None
    try:
        queue = [i for i, domain in enumerate(domains) if domain != -1]
        _propagate(domains, constraints, touching, queue)
    except Infeasible:
        return None
    if domains.count(1) > budget:
        return None
    variable = _select(domains, touching, constraints)
    if variable is None:
        return domains[:]
    for value in (0, 1):  # paper first: it directly minimises ink cells
        if value == 1 and domains.count(1) >= budget:
            continue
        branch = domains[:]
        branch[variable] = value
        found = _feasible(branch, constraints, touching, budget)
        if found is not None:
            return found
    return None


def _components(constraints, variable_count):
    """Split the constraint/variable graph into connected components."""
    adjacency = [set() for _ in range(variable_count)]
    involved = [False] * variable_count
    for constraint in constraints:
        if constraint['lo'] > constraint['hi']:
            raise Infeasible('Target cell cannot be reached within tolerance.')
        variables = [variable for variable, _weight in constraint['terms']]
        for variable in variables:
            involved[variable] = True
        for index, variable in enumerate(variables):
            adjacency[variable].update(variables[:index])
            adjacency[variable].update(variables[index + 1:])
    component_of = [-1] * variable_count
    groups = []
    for start in range(variable_count):
        if not involved[start] or component_of[start] != -1:
            continue
        component_id = len(groups)
        stack = [start]
        component_of[start] = component_id
        members = []
        while stack:
            variable = stack.pop()
            members.append(variable)
            for neighbour in adjacency[variable]:
                if component_of[neighbour] == -1:
                    component_of[neighbour] = component_id
                    stack.append(neighbour)
        groups.append(members)
    return groups, component_of


def _remap(constraints, component_of, component_id, members):
    """Rebuild one component's constraints with compact local indices."""
    local_index = {global_index: local for local, global_index in enumerate(members)}
    local_constraints = []
    for constraint in constraints:
        terms = [(local_index[v], weight)
                 for v, weight in constraint['terms']
                 if component_of[v] == component_id]
        if terms:
            local_constraints.append({
                'terms': terms, 'lo': constraint['lo'], 'hi': constraint['hi']})
    touching = [[] for _ in members]
    for constraint_id, constraint in enumerate(local_constraints):
        for variable, _weight in constraint['terms']:
            touching[variable].append(constraint_id)
    return local_constraints, touching


def _solve_component(local_constraints, touching, size):
    """Minimum-ink assignment for one connected component, or None."""
    # Fast path: interval propagation alone may settle every position.
    domains = [-1] * size
    try:
        _propagate(domains, local_constraints, touching, [])
    except Infeasible:
        return None
    if all(domain != -1 for domain in domains):
        if _satisfied(domains, local_constraints):
            return domains
        return None
    full = _feasible(domains[:], local_constraints, touching, size)
    if full is None:
        return None
    high = full.count(1)
    low = 0
    while low < high:  # feasibility is monotone in the ink budget
        middle = (low + high) // 2
        if _feasible([-1] * size, local_constraints, touching, middle) is None:
            low = middle + 1
        else:
            high = middle
    return _feasible([-1] * size, local_constraints, touching, low)


def _satisfied(domains, constraints):
    """Check a complete assignment against every local interval."""
    for constraint in constraints:
        ink = sum(weight for variable, weight in constraint['terms']
                  if domains[variable] == 1)
        if not constraint['lo'] <= ink <= constraint['hi']:
            return False
    return True


def _solve_singleton(variable, constraints):
    """Resolve a component containing one variable by interval intersection."""
    can_paper = can_ink = True
    for constraint in constraints:
        weight = constraint['terms'][0][1]
        ink_min = -(-constraint['lo'] // weight)      # ceil(lo / weight)
        ink_max = constraint['hi'] // weight
        if ink_min > 1 or ink_max < 0:
            return None
        if ink_min >= 1:
            can_paper = False
        if ink_max <= 0:
            can_ink = False
    if can_paper:
        return [0]
    if can_ink:
        return [1]
    return None


def solve(constraints, variable_count):
    """Find the binary assignment with the fewest ink cells.

    Returns a list of 0/1 values, or ``None`` when no plate satisfies both
    viewing angles. Variables absent from every constraint default to paper.
    """
    import sys
    previous_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(previous_limit, RECURSION_LIMIT))
    try:
        try:
            groups, component_of = _components(constraints, variable_count)
        except Infeasible:
            return None
        assignment = [0] * variable_count
        constraints_by_component = {}
        for constraint in constraints:
            for variable, _weight in constraint['terms']:
                component_id = component_of[variable]
                constraints_by_component.setdefault(component_id, []).append(constraint)
                break
        for component_id, members in enumerate(groups):
            group_constraints = constraints_by_component[component_id]
            if len(members) == 1:
                local_solution = _solve_singleton(members[0], group_constraints)
            else:
                local_constraints, touching = _remap(
                    constraints, component_of, component_id, members)
                local_solution = _solve_component(
                    local_constraints, touching, len(members))
            if local_solution is None:
                return None
            for local, global_index in enumerate(members):
                assignment[global_index] = local_solution[local]
        return assignment
    finally:
        sys.setrecursionlimit(previous_limit)
