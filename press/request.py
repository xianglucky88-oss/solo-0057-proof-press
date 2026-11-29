import base64
import binascii
import json

from .chart import chart
from .raster import Raster
from .separation import PLATES
from .settings import Settings

MAX_BODY = 2 * 1024 * 1024


def _read_json(environ):
    if environ.get('CONTENT_TYPE', '').partition(';')[0] != 'application/json':
        raise ValueError('Expected application/json.')
    length = int(environ.get('CONTENT_LENGTH') or 0)
    if not 0 < length <= MAX_BODY:
        raise ValueError('Request exceeds the input limit or is empty.')
    request = json.loads(environ['wsgi.input'].read(length))
    if not isinstance(request, dict):
        raise ValueError('Request must be an object.')
    return request


def read_request(environ):
    request = _read_json(environ)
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


def read_measure_request(environ):
    request = _read_json(environ)
    width, height = request.get('width'), request.get('height')
    if not (type(width) is int and type(height) is int
            and 1 <= width <= 512 and 1 <= height <= 512):
        raise ValueError('Bad paper size.')
    measurements = request.get('measurements')
    if not isinstance(measurements, dict):
        raise ValueError('Expected per-plate measurements.')
    scans = {}
    for name in PLATES:
        encoded = measurements.get(name)
        if not isinstance(encoded, str):
            raise ValueError(f'Missing measurement for plate {name}.')
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError(f'Invalid measurement for plate {name}.') from error
        if len(raw) != width * height:
            raise ValueError(
                f'Measurement {name} must keep the paper size {width} × {height}.')
        scans[name] = raw
    return width, height, scans
