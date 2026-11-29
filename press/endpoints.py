"""HTTP endpoints for the continuous card run.

``POST /api/preview`` returns reading-direction sheets before planning so the
operator can draw protected areas.  ``POST /api/plan`` stores the parsed
delivery order under a token and returns the fewest-cleaning feeding plan.
``POST /api/verify`` replays the crew's directions and cleanings against that
stored batch and returns every sheet's actual composite plus any out-of-
tolerance paper points.  ``GET /api/batch/<token>`` re-serves a batch's
reading-direction sheets.
"""

from .batch_workflow import batch_request, plan_request, preview_request, verify_request
from .request import read_document
from .response import send_json


def _post(handler, environ, start):
    try:
        return send_json(start, '200 OK', handler(read_document(environ)))
    except (ValueError, RecursionError) as error:
        return send_json(start, '400 Bad Request', {'error': str(error)})


def api_plan(environ, start):
    return _post(plan_request, environ, start)


def api_preview(environ, start):
    return _post(preview_request, environ, start)


def api_verify(environ, start):
    return _post(verify_request, environ, start)


def api_batch(key, start):
    try:
        return send_json(start, '200 OK', batch_request(key))
    except ValueError as error:
        return send_json(start, '404 Not Found', {'error': str(error)})
