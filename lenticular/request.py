"""HTTP request decoding for the lenticular proofing station."""
import base64
import binascii
import json

from .workorder import parse_order

MAX_BODY = 16 * 1024 * 1024


def _read_json(environ):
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
    return document


def read_solve_request(environ):
    return parse_order(_read_json(environ))


def read_grade_request(environ):
    document = _read_json(environ)
    order = parse_order(document)
    encoded = document.get('plate')
    if not isinstance(encoded, str):
        raise ValueError('Expected a base64 binary black plate.')
    try:
        plate = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError('Invalid plate bytes.') from error
    return order, plate
