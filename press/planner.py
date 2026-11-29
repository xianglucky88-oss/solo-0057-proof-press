"""Minimum-cleaning press planning.

The print sequence is fixed by the delivery order. At every card we choose an
allowed loading orientation and, in a permitted preceding gap, whether to
clean the rollers (resetting every contact point to zero ink). A plan is
feasible only when every protected region stays within the RGB tolerance of a
clean proof. Among feasible plans we minimize the number of cleanings.
"""

from .simulation import evaluate_light, fresh_wheel


def _cleanable_before(batch, index):
    if index == 0:
        return False
    card = batch.cards[index]
    return (index - 1) in batch.clean_gaps and (index - 1) in card.clean_before_gaps


def _next_states(batch, index, wheel, evaluation_cache):
    """Return feasible ``(wheel_after, orientation, cleaned)`` transitions."""
    card = batch.cards[index]
    transitions = []
    options = [(orientation, False) for orientation in sorted(card.orientations)]
    if _cleanable_before(batch, index):
        options += [(orientation, True) for orientation in sorted(card.orientations)]
    for orientation, cleaned in options:
        start_wheel = fresh_wheel(len(batch.contacts)) if cleaned else wheel
        key = (index, orientation, start_wheel)
        record = evaluation_cache.get(key)
        if record is None:
            record = evaluate_light(start_wheel, card, orientation, batch.contacts)
            evaluation_cache[key] = record
        if record['ok']:
            transitions.append((record['wheel'], orientation, cleaned, record))
    return transitions


def plan_batch(batch):
    """Search for a feasible plan using the fewest cleanings."""
    cards = batch.cards
    evaluation_cache = {}
    memo = {}

    def search(index, wheel):
        if index == len(cards):
            return (0, ())
        key = (index, wheel)
        if key in memo:
            return memo[key]
        best = None
        for wheel_after, orientation, cleaned, _ in _next_states(
                batch, index, wheel, evaluation_cache):
            tail_result = search(index + 1, wheel_after)
            if tail_result is None:
                continue
            cost, tail = tail_result
            candidate = (cost + (1 if cleaned else 0),
                         ((orientation, cleaned),) + tail)
            if best is None or candidate[0] < best[0]:
                best = candidate
        memo[key] = best
        return best

    result = search(0, fresh_wheel(len(batch.contacts)))
    if result is None:
        return {'feasible': False, 'cleanings': None, 'steps': [], 'reason': _infeasibility(batch)}
    cleanings, choices = result
    steps = [{'index': index, 'orientation': orientation,
              'clean_before': cleaned,
              'gap': index - 1 if cleaned and index > 0 else None}
             for index, (orientation, cleaned) in enumerate(choices)]
    return {'feasible': True, 'cleanings': cleanings, 'steps': steps}


def _infeasibility(batch):
    """Explain a failed search with the first dead-end encountered."""
    evaluation_cache = {}

    def search(index, wheel):
        if index == len(batch.cards):
            return None
        card = batch.cards[index]
        transitions = _next_states(batch, index, wheel, evaluation_cache)
        if not transitions:
            if not card.regions or card.tolerance is None:
                return f'Card {index + 1} ({card.name}) has no feasible transition.'
            return (f'Card {index + 1} ({card.name}): every allowed orientation '
                    'pushes a protected region beyond the RGB tolerance.')
        for wheel_after, _, _, _ in transitions:
            reason = search(index + 1, wheel_after)
            if reason is None:
                return None
        return f'Card {index + 1} ({card.name}): no transition leads to a feasible run.'

    return search(0, fresh_wheel(len(batch.contacts))) or 'No feasible press plan exists.'
