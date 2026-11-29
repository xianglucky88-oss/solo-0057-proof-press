import os
from wsgiref.simple_server import make_server

from .request import read_request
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

    if path == '/api/lenticular/solve' and method == 'POST':
        from lenticular.request import read_solve_request
        from lenticular.workflow import solve_order
        try:
            output = solve_order(read_solve_request(environ))
        except ValueError as error:
            return send_json(start, '400 Bad Request', {'error': str(error)})
        status = '200 OK' if output.get('solvable') else '422 Unprocessable Entity'
        return send_json(start, status, output)

    if path == '/api/lenticular/grade' and method == 'POST':
        from lenticular.request import read_grade_request
        from lenticular.workflow import grade_order
        try:
            order, plate = read_grade_request(environ)
            output = grade_order(order, plate)
        except ValueError as error:
            return send_json(start, '400 Bad Request', {'error': str(error)})
        status = '200 OK' if output.get('passed') else '422 Unprocessable Entity'
        return send_json(start, status, output)

    if path == '/api/lenticular/demo' and method == 'GET':
        from lenticular.demo import build_demo_order
        return send_json(start, '200 OK', build_demo_order())

    if method == 'GET' and path != '/api/proof':
        return serve(path, start)
    return send_json(start, '405 Method Not Allowed', {'error':'Wrong method.'})


def run():
    port = int(os.environ.get('PORT','8057'))
    with make_server('127.0.0.1', port, application) as server:
        print(f'Proof Press at http://127.0.0.1:{port}', flush=True)
        server.serve_forever()
