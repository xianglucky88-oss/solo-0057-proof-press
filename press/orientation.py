"""Loading directions for the card feeder and the reading-direction mapping."""

FORWARD = 'forward'
TURN = 'turn'

LABELS = {FORWARD: 'Forward', TURN: 'Turned half'}

_ALIASES = {
    'forward': FORWARD, 'forwards': FORWARD, 'normal': FORWARD,
    'straight': FORWARD, 'as-read': FORWARD, 'as_read': FORWARD,
    'reading': FORWARD, 'up': FORWARD, '0': FORWARD, 'none': FORWARD,
    'turn': TURN, 'turned': TURN, 'reverse': TURN, 'reversed': TURN,
    'half': TURN, 'half-turn': TURN, 'half_turn': TURN, 'halfway': TURN,
    'flip': TURN, 'flipped': TURN, 'rotate': TURN, 'rotated': TURN,
    'rotated-180': TURN, 'rotated_180': TURN, 'turn-half': TURN,
    'turn_half': TURN, '180': TURN,
    '正向': FORWARD, '正向装纸': FORWARD,
    '转半圈': TURN, '半圈': TURN, '翻转': TURN, '倒置': TURN,
}


def parse_orientation(value, field='orientation'):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError(f'{field} must be "forward" or "turn".')
    key = str(value).strip().lower()
    if key in _ALIASES:
        return _ALIASES[key]
    raise ValueError(f'{field} must be "forward" or "turn".')


def normalize_orientations(values, field='orientations'):
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, (list, tuple)) or not values:
        raise ValueError(f'{field} must name at least one direction.')
    result = []
    for item in values:
        orientation = parse_orientation(item, field)
        if orientation not in result:
            result.append(orientation)
    if FORWARD in result and TURN in result:
        return (FORWARD, TURN)
    return (result[0],)


def reading_point(point, width, height, orientation):
    """Map a feeder-frame contact point to the card as the operator reads it."""
    x, y = point
    if orientation == TURN:
        return width - 1 - x, height - 1 - y
    return x, y
