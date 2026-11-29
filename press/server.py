import os
from wsgiref.simple_server import make_server

from .request import read_request, read_retouch
from .response import send_json
from .static import serve
from .workflow import proof
from .retouch import retouch, plate


def application(environ, start):
    path, method = environ.get('PATH_INFO'), environ.get('REQUEST_METHOD')
    if method == 'POST' and path in ('/api/proof', '/api/retouch', '/api/plate'):
        try:
            if path == '/api/proof':
                raster, settings = read_request(environ)
                output = proof(raster, settings)
            else:
                raster, settings, document = read_retouch(environ)
                output = retouch(raster, settings, document) \
                    if path == '/api/retouch' \
                    else plate(raster, settings, document)
        except (ValueError, RecursionError) as error:
            return send_json(start, '400 Bad Request', {'error': str(error)})
        return send_json(start, '200 OK', output)
    if method == 'GET' and path not in ('/api/proof', '/api/retouch',
                                        '/api/plate'):
        return serve(path, start)
    return send_json(start, '405 Method Not Allowed', {'error':'Wrong method.'})


def run():
    port = int(os.environ.get('PORT','8057'))
    with make_server('127.0.0.1', port, application) as server:
        print(f'Proof Press at http://127.0.0.1:{port}', flush=True)
        server.serve_forever()
