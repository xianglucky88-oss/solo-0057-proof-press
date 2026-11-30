import json
import os
from wsgiref.simple_server import make_server

from .request import read_request
from .response import send_json
from .static import serve
from .storage import Store
from .workflow import proof

store = Store()


def application(environ, start):
    path, method = environ.get('PATH_INFO'), environ.get('REQUEST_METHOD')
    try:
        if path == '/api/proof' and method == 'POST':
            raster, settings = read_request(environ)
            return send_json(start, '200 OK', proof(raster, settings, store))
        if path == '/api/calibrations' and method == 'GET':
            return send_json(start, '200 OK', {'calibrations': store.list_calibrations()})
        if path == '/api/calibrations' and method == 'POST':
            length = int(environ.get('CONTENT_LENGTH') or 0)
            document = _read_json(environ, length)
            record_id, _ = store.save_calibration(document)
            return send_json(start, '200 OK', {'id': record_id})
        if path == '/api/jobs' and method == 'GET':
            return send_json(start, '200 OK', {'jobs': store.list_jobs()})
        if path.startswith('/api/jobs/') and method == 'GET':
            job = store.get_job(path.rsplit('/', 1)[1])
            return send_json(start, '200 OK', job)
    except KeyError as error:
        return send_json(start, '404 Not Found', {'error': str(error).strip("'")})
    except (ValueError, RecursionError) as error:
        return send_json(start, '400 Bad Request', {'error': str(error)})
    if method == 'GET':
        return serve(path, start)
    return send_json(start, '405 Method Not Allowed', {'error': 'Wrong method.'})


def _read_json(environ, length):
    if environ.get('CONTENT_TYPE', '').partition(';')[0] != 'application/json':
        raise ValueError('Expected application/json.')
    if not 0 < length <= 2 * 1024 * 1024:
        raise ValueError('Request exceeds the input limit or is empty.')
    document = json.loads(environ['wsgi.input'].read(length))
    if not isinstance(document, dict):
        raise ValueError('Request must be an object.')
    return document


def run():
    port = int(os.environ.get('PORT', '8057'))
    with make_server('127.0.0.1', port, application) as server:
        print(f'Proof Press at http://127.0.0.1:{port}', flush=True)
        server.serve_forever()
