"""Convenience facade for the fold-over window work order.

The implementation lives in the focused ``fold_*`` modules; this module simply
re-exports the entry points under short names::

    from press.fold import parse, solve, FoldRejected

``solve`` takes the front and back rasters, the existing :class:`Settings`, and
a raw work-order document, and returns the two registered plate sets, one
carton image per die-cut / crease condition, the chosen back-plate retouch and
a downloadable ZIP.  ``FoldRejected`` carries the per-condition window/glue
failures.
"""

from .fold_order import Condition, WorkOrder, parse
from .fold_workflow import FoldRejected, base_plates, solve

__all__ = ('Condition', 'WorkOrder', 'parse', 'solve', 'FoldRejected',
           'base_plates')
