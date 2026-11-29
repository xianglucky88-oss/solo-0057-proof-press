import base64
import binascii
import json

from .raster import LIMIT
from .repro_settings import ReproJob
from .png_decode import gray_plate, rgb_proof

MAX_BODY = 32 * 1024 * 1024
PLATE_KEYS = ('plate_c', 'plate_m', 'plate_y', 'plate_k')


def _decode_image(document, key, kind):
    encoded = document.get(key)
    if not isinstance(encoded, str):
        raise ValueError(f'Missing {kind} image "{key}".')
    try:
        blob = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError(f'Invalid base64 in {kind} image "{key}".') from error
    return blob


def read_repro_request(environ):
    if environ.get('CONTENT_TYPE', '').partition(';')[0] != 'application/json':
        raise ValueError('Expected application/json.')
    length = int(environ.get('CONTENT_LENGTH') or 0)
    if not 0 < length <= MAX_BODY:
        raise ValueError('Request exceeds the input limit or is empty.')
    try:
        document = json.loads(environ['wsgi.input'].read(length))
    except json.JSONDecodeError as error:
        raise ValueError('Invalid JSON document.') from error
    if not isinstance(document, dict):
        raise ValueError('Request must be an object.')
    job = ReproJob.parse(document.get('settings', {}))

    planes = []
    width = height = None
    for key in PLATE_KEYS:
        w, h, plane = gray_plate(_decode_image(document, key, 'plate'))
        if width is None:
            width, height = w, h
        elif (w, h) != (width, height):
            raise ValueError('All four plates must share one size.')
        planes.append(plane)
    if not (1 <= width <= LIMIT and 1 <= height <= LIMIT):
        raise ValueError(f'Use images up to {LIMIT} × {LIMIT} pixels.')

    pw, ph, proof = rgb_proof(_decode_image(document, 'proof', 'proof'))
    if (pw, ph) != (width, height):
        raise ValueError('The RGB proof must match the plate size.')
    return planes, proof, width, height, job
