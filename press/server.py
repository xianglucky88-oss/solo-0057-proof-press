import os
from wsgiref.simple_server import make_server

from .request import read_fold, read_request
from .response import send_json
from .static import serve
from .workflow import proof
from .fold_workflow import FoldRejected, solve as fold_solve


def application(environ, start):
    path, method = environ.get('PATH_INFO'), environ.get('REQUEST_METHOD')
    if method == 'POST' and path in ('/api/proof', '/api/fold'):
        try:
            if path == '/api/proof':
                raster, settings = read_request(environ)
                output = proof(raster, settings)
            else:
                front, back, settings, document = read_fold(environ)
                output = fold_solve(front, back, settings, document)
        except FoldRejected as error:
            details = {'error': str(error), 'failures': error.failures}
            if error.order is not None:
                details['nominal'] = {'crease': error.order.crease,
                                      'window': error.order.window.as_dict()}
            return send_json(start, '422 Unprocessable Entity', details)
        except (ValueError, RecursionError) as error:
            return send_json(start, '400 Bad Request', {'error': str(error)})
        return send_json(start, '200 OK', output)
    if method == 'GET' and path not in ('/api/proof', '/api/fold'):
        return serve(path, start)
    return send_json(start, '405 Method Not Allowed', {'error':'Wrong method.'})


def run():
    port = int(os.environ.get('PORT','8057'))
    with make_server('127.0.0.1', port, application) as server:
        print(f'Proof Press at http://127.0.0.1:{port}', flush=True)
        server.serve_forever()
