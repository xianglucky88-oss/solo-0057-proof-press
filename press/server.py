import json
import os
from wsgiref.simple_server import make_server

from .lenticular import design_plate, import_plate
from .request import read_request
from .response import send_json
from .static import serve
from .workflow import proof

MAX_BODY = 8 * 1024 * 1024


def _read_json(environ):
    if environ.get('CONTENT_TYPE', '').partition(';')[0] != 'application/json':
        raise ValueError('Expected application/json.')
    try:
        length = int(environ.get('CONTENT_LENGTH') or 0)
    except (TypeError, ValueError) as error:
        raise ValueError('Invalid content length.') from error
    if not 0 < length <= MAX_BODY:
        raise ValueError('Request exceeds the input limit or is empty.')
    try:
        document = json.loads(environ['wsgi.input'].read(length))
    except json.JSONDecodeError as error:
        raise ValueError('Malformed JSON work order.') from error
    if not isinstance(document, dict):
        raise ValueError('Request must be an object.')
    return document


def application(environ, start):
    path, method = environ.get('PATH_INFO'), environ.get('REQUEST_METHOD')
    if path == '/api/proof' and method == 'POST':
        try:
            raster, settings = read_request(environ)
            output = proof(raster, settings)
        except (ValueError, RecursionError) as error:
            return send_json(start, '400 Bad Request', {'error': str(error)})
        return send_json(start, '200 OK', output)
    if path == '/api/lenticular' and method == 'POST':
        try:
            document = _read_json(environ)
            output = import_plate(document) if 'plate' in document else design_plate(document)
        except (ValueError, RecursionError) as error:
            return send_json(start, '400 Bad Request', {'error': str(error)})
        if output is None:
            # Both angles cannot share one qualified plate: keep the last
            # downloadable plate on the client and report no solution.
            return send_json(start, '422 Unprocessable Entity',
                             {'error': 'No black plate satisfies both viewing angles.',
                              'solvable': False})
        return send_json(start, '200 OK', output)
    if method == 'GET' and path not in ('/api/proof', '/api/lenticular'):
        return serve(path, start)
    return send_json(start, '405 Method Not Allowed', {'error': 'Wrong method.'})


def run():
    port = int(os.environ.get('PORT', '8057'))
    with make_server('127.0.0.1', port, application) as server:
        print(f'Proof Press at http://127.0.0.1:{port}', flush=True)
        server.serve_forever()
