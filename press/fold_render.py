"""Folded-product rendering and per-condition verification.

The finished carton is viewed from the front of the fixed left panel.  A
folded-view pixel ``(vx, vy)`` maps to a flat-sheet x of ``origin_x + vx``:

* on the left panel outside the window it shows that side's **front** inks;
* through the window, and on any right-panel material that sticks out past the
  left edge, it shows the right panel's **back** side, whose ink at folded x
  sits on the sheet pixel ``2*crease - 1 - x``.

Colours use the existing paper/ink composite with a single final round, so a
binary plate combination yields exactly one RGB triple (see
``fold_solver.palette``).  The glue sits between the two panels, so its check
reads the *hidden* backing combination rather than the visible front inks.
"""

from .geometry import product_outline
from .paper import PAPERS
from .fold_solver import EMPTY_COMBO, combo_at, palette


def render(plates_front, plates_back, condition, width, height, paper):
    """Return ``(rgb_bytes, outline)`` for one die/crease condition."""
    colours = palette(PAPERS[paper])
    crease, window = condition.crease, condition.window
    origin_x, origin_y, out_width, out_height = product_outline(
        crease, width, height)
    output = bytearray(out_width * out_height * 3)
    for vy in range(out_height):
        y = origin_y + vy
        for vx in range(out_width):
            x = origin_x + vx
            shows_back = x < 0 or (x < crease and window.contains(x, y))
            if shows_back:
                back_x = 2 * crease - 1 - x
                if 0 <= back_x < width and 0 <= y < height:
                    rgb = colours[combo_at(plates_back, y * width + back_x)]
                else:
                    rgb = PAPERS[paper]
            elif 0 <= x < width and 0 <= y < height:
                rgb = colours[combo_at(plates_front, y * width + x)]
            else:
                rgb = PAPERS[paper]
            base = (vy * out_width + vx) * 3
            output[base:base + 3] = bytes(rgb)
    return bytes(output), (origin_x, origin_y, out_width, out_height)


def _rendered_at(rendered, outline, x, y):
    origin_x, origin_y, out_width, out_height = outline
    vx, vy = x - origin_x, y - origin_y
    if not (0 <= vx < out_width and 0 <= vy < out_height):
        return None
    base = (vy * out_width + vx) * 3
    return tuple(rendered[base:base + 3])


def verify(rendered, outline, plates_back, order, condition, width, height):
    """Check the window sign-off and the glue cleanliness of one condition.

    Window pixels are compared to the sign-off sample using the RGB actually
    rendered into the carton image.  Glue pixels are checked on the hidden
    backing combination, which must be bare paper.
    """
    crease, window = condition.crease, condition.window
    size = order.window.width * order.window.height
    worst = 0
    mismatches = []
    for j in range(order.window.height):
        for i in range(order.window.width):
            x, y = window.x + i, window.y + j
            rgb = _rendered_at(rendered, outline, x, y)
            target = order.signature[j * order.window.width + i]
            tolerance = order.tolerance[j * order.window.width + i]
            if rgb is None:
                mismatches.append({'pixel': [x, y], 'reason': 'outside-outline'})
                worst = 256
                continue
            excess = max(abs(rgb[c] - target[c]) - tolerance[c] for c in range(3))
            if excess > 0:
                mismatches.append({'pixel': [x, y], 'rgb': list(rgb),
                                   'target': list(target),
                                   'tolerance': list(tolerance)})
                worst = max(worst, excess)
    glue_ink = 0
    glue_leaks = []
    for glue_index, glue in enumerate(condition.glues):
        for j in range(glue.height):
            for i in range(glue.width):
                back_x = 2 * crease - 1 - (glue.x + i)
                back_y = glue.y + j
                if not (0 <= back_x < width and 0 <= back_y < height):
                    glue_leaks.append({'glue': glue_index,
                                       'pixel': [glue.x + i, glue.y + j],
                                       'reason': 'unbacked'})
                    glue_ink += 1
                    continue
                if combo_at(plates_back, back_y * width + back_x) != EMPTY_COMBO:
                    glue_leaks.append({'glue': glue_index,
                                       'pixel': [glue.x + i, glue.y + j]})
                    glue_ink += 1
    return {
        'signature': {'pass': not mismatches, 'mismatches': mismatches,
                      'windowPixels': size, 'worstExcess': worst},
        'glue': {'pass': glue_ink == 0, 'inkPixels': glue_ink,
                 'leaks': glue_leaks},
    }
