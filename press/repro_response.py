import base64
import json


def _b64(blob):
    return base64.b64encode(blob).decode('ascii')


def repro_payload(result, width, height):
    images = {name: _b64(blob) for name, blob in result['images'].items()}
    payload = {
        'verdict': result['verdict'],
        'message': result['message'],
        'failure': result['failure'],
        'coverage': result['coverage'],
        'images': images,
        'width': width,
        'height': height,
    }
    if result['verdict'] == 'remake':
        payload['remade_plate'] = result['remade_plate']
        payload['plate_png'] = _b64(result['plate_png'])
        bundle = result['recompute']
        payload['recompute'] = {
            'record_json': json.dumps(bundle['record'], separators=(',', ':')),
            'script': bundle['script'],
        }
    if result['verdict'] == 'impossible':
        payload['block'] = result['block']
    return payload
