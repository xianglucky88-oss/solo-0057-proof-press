import base64
import binascii
import json

from .chart import chart
from .raster import Raster
from .settings import Settings

MAX_BODY = 64 * 1024 * 1024


def read_document(environ):
    """Read the JSON body of a POST, rejecting wrong types and huge payloads."""
    if environ.get('CONTENT_TYPE', '').partition(';')[0] != 'application/json':
        raise ValueError('Expected application/json.')
    length = int(environ.get('CONTENT_LENGTH') or 0)
    if not 0 < length <= MAX_BODY:
        raise ValueError('Request exceeds the input limit or is empty.')
    try:
        document = json.loads(environ['wsgi.input'].read(length))
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError('Request body must be valid JSON.') from error
    if not isinstance(document, dict):
        raise ValueError('Request must be an object.')
    return document


def read_request(environ):
    request = read_document(environ)
    if 'pixels' in request:
        encoded = request['pixels']
        if not isinstance(encoded, str):
            raise ValueError('Expected base64 image bytes.')
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError('Invalid image bytes.') from error
        raster = Raster(request.get('width'), request.get('height'), raw)
    else:
        raster = chart()
    return raster, Settings.parse(request.get('settings', {}))
