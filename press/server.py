import os
from wsgiref.simple_server import make_server

from .impose import impose
from .request import read_imposition, read_request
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
    if path == '/api/impose' and method == 'POST':
        try:
            output = impose(read_imposition(environ))
        except (ValueError, RecursionError) as error:
            return send_json(start, '400 Bad Request', {'error': str(error)})
        return send_json(start, '200 OK', output)
    if method == 'GET' and not path.startswith('/api/'):
        return serve(path, start)
    return send_json(start, '405 Method Not Allowed', {'error':'Wrong method.'})


def run():
    port = int(os.environ.get('PORT','8057'))
    with make_server('127.0.0.1', port, application) as server:
        print(f'Proof Press at http://127.0.0.1:{port}', flush=True)
        server.serve_forever()
