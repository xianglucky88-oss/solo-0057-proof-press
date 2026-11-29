import os
from wsgiref.simple_server import make_server

from .batch_api import handle_plan, handle_sample, handle_template, handle_verify
from .request import read_request
from .response import send_json
from .static import serve
from .workflow import proof


def application(environ, start):
    path, method = environ.get('PATH_INFO'), environ.get('REQUEST_METHOD')
    routes = {
        '/api/proof': ('POST', lambda: proof(*read_request(environ))),
        '/api/batch/plan': ('POST', lambda: handle_plan(environ)),
        '/api/batch/verify': ('POST', lambda: handle_verify(environ)),
        '/api/batch/sample': ('GET', lambda: handle_sample(environ)),
        '/api/batch/template': ('GET', lambda: handle_template(environ)),
    }
    if path in routes:
        expected, handler = routes[path]
        if method != expected:
            return send_json(start, '405 Method Not Allowed', {'error': 'Wrong method.'})
        try:
            output = handler()
        except (ValueError, RecursionError, KeyError) as error:
            return send_json(start, '400 Bad Request', {'error': str(error)})
        return send_json(start, '200 OK', output)
    if method == 'GET':
        return serve(path, start)
    return send_json(start, '405 Method Not Allowed', {'error': 'Wrong method.'})


def run():
    port = int(os.environ.get('PORT', '8057'))
    with make_server('127.0.0.1', port, application) as server:
        print(f'Proof Press at http://127.0.0.1:{port}', flush=True)
        server.serve_forever()
