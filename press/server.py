import os
from wsgiref.simple_server import make_server

from .endpoints import api_batch, api_plan, api_preview, api_verify
from .request import read_request
from .response import send_json
from .static import serve
from .workflow import proof


POST_ROUTES = {
    '/api/plan': api_plan,
    '/api/preview': api_preview,
    '/api/verify': api_verify,
}


def _proof(environ, start):
    try:
        raster, settings = read_request(environ)
        output = proof(raster, settings)
    except (ValueError, RecursionError) as error:
        return send_json(start, '400 Bad Request', {'error': str(error)})
    return send_json(start, '200 OK', output)


POST_ROUTES['/api/proof'] = _proof


def application(environ, start):
    path, method = environ.get('PATH_INFO'), environ.get('REQUEST_METHOD')
    if method == 'POST':
        handler = POST_ROUTES.get(path)
        if handler is not None:
            return handler(environ, start)
        return send_json(start, '404 Not Found', {'error': 'Unknown endpoint.'})
    if method == 'GET' and path.startswith('/api/batch/'):
        return api_batch(path[len('/api/batch/'):], start)
    if method == 'GET' and not path.startswith('/api/'):
        return serve(path, start)
    return send_json(start, '405 Method Not Allowed', {'error': 'Wrong method.'})


def run():
    port = int(os.environ.get('PORT', '8057'))
    with make_server('127.0.0.1', port, application) as server:
        print(f'Proof Press at http://127.0.0.1:{port}', flush=True)
        server.serve_forever()
