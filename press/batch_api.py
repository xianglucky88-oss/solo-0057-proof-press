"""HTTP request parsing for batch planning and run verification."""

import json

from .delivery import parse_batch, parse_steps
from .planner import plan_batch
from .report import build_plan_report, build_run_report
from .sample import sample_batch_document
from .simulation import NORMAL, REVERSED

MAX_BATCH_BODY = 16 * 1024 * 1024


def _read_json(environ, limit):
    if environ.get('CONTENT_TYPE', '').partition(';')[0] != 'application/json':
        raise ValueError('Expected application/json.')
    length = int(environ.get('CONTENT_LENGTH') or 0)
    if not 0 < length <= limit:
        raise ValueError('Request exceeds the input limit or is empty.')
    document = json.loads(environ['wsgi.input'].read(length))
    if not isinstance(document, dict):
        raise ValueError('Request must be an object.')
    return document


def handle_plan(environ):
    document = _read_json(environ, MAX_BATCH_BODY)
    batch = parse_batch(document.get('batch', document))
    plan = plan_batch(batch)
    return build_plan_report(batch, plan)


def handle_verify(environ):
    document = _read_json(environ, MAX_BATCH_BODY)
    batch = parse_batch(document.get('batch', document))
    steps = parse_steps(document, batch)
    return build_run_report(batch, steps)


def handle_sample(environ):
    return sample_batch_document()


def handle_template(environ):
    return {
        'contacts': [[0, 0]],
        'clean_gaps': [],
        'cards': [{
            'name': 'Card 1',
            'raster': {'width': 0, 'height': 0, 'pixels': ''},
            'settings': {'paper': 'white', 'black': 75, 'ink': 260,
                         'cell': 5, 'offsets': [[0, 0]] * 4},
            'orientations': [NORMAL, REVERSED],
            'clean_before_gaps': [],
            'regions': [],
            'tolerance': 0,
        }],
    }
