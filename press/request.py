import base64
import binascii
import json

from .chart import chart
from .raster import Raster
from .settings import Settings

MAX_BODY = 2 * 1024 * 1024


def read_body(environ):
    if environ.get('CONTENT_TYPE', '').partition(';')[0] != 'application/json':
        raise ValueError('Expected application/json.')
    length = int(environ.get('CONTENT_LENGTH') or 0)
    if not 0 < length <= MAX_BODY:
        raise ValueError('Request exceeds the input limit or is empty.')
    request = json.loads(environ['wsgi.input'].read(length))
    if not isinstance(request, dict):
        raise ValueError('Request must be an object.')
    return request


def read_raster(request):
    if 'pixels' in request:
        encoded = request['pixels']
        if not isinstance(encoded, str):
            raise ValueError('Expected base64 image bytes.')
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError('Invalid image bytes.') from error
        return Raster(request.get('width'), request.get('height'), raw)
    return chart()


def read_request(environ):
    request = read_body(environ)
    return read_raster(request), Settings.parse(request.get('settings', {}))


def read_retouch(environ):
    request = read_body(environ)
    return read_raster(request), Settings.parse(request.get('settings', {})), request
