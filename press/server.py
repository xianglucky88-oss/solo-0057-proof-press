import os
from wsgiref.simple_server import make_server

from .request import read_request
from .repro_request import read_repro_request
from .repro_workflow import run_repro
from .repro_response import repro_payload
from .response import send_json
from .static import serve
from .workflow import proof


def application(environ, start):
    path, method = environ.get('PATH_INFO'), environ.get('REQUEST_METHOD')
    if path == '/api/proof' and method == 'POST':
        try:
            raster, settings = read_request(environ)
            output = proof(raster, settings)
        except (ValueError, RecursionError) as error:
            return send_json(start, '400 Bad Request', {'error': str(error)})
        return send_json(start, '200 OK', output)
    if path == '/api/repro' and method == 'POST':
        try:
            planes, proof_rgb, width, height, job = read_repro_request(environ)
            result = run_repro(planes, proof_rgb, width, height, job)
            output = repro_payload(result, width, height)
        except (ValueError, RecursionError, RuntimeError) as error:
            return send_json(start, '400 Bad Request', {'error': str(error)})
        return send_json(start, '200 OK', output)
    if method == 'GET' and path != '/api/proof' and path != '/api/repro':
        return serve(path, start)
    return send_json(start, '405 Method Not Allowed', {'error':'Wrong method.'})


def run():
    port = int(os.environ.get('PORT','8057'))
    with make_server('127.0.0.1', port, application) as server:
        print(f'Proof Press at http://127.0.0.1:{port}', flush=True)
        server.serve_forever()
