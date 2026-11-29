import base64
import json
import sys
import threading
import urllib.request
from pathlib import Path
from wsgiref.simple_server import make_server

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.png import encode_png
from press.server import application

WHITE = [250, 249, 244]


def post(path, payload):
    request = urllib.request.Request(
        f'http://127.0.0.1:8099{path}',
        data=json.dumps(payload).encode(),
        headers={'Content-Type': 'application/json'},
        method='POST')
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def get(path):
    with urllib.request.urlopen(f'http://127.0.0.1:8099{path}') as response:
        return response.status, response.read(), response.headers['Content-Type']


def feasible_order():
    samples = [[{'x': 0, 'y': 0, 'weight': 1}]]
    return {
        'width': 1, 'height': 1, 'paper': 'white', 'offset': [0, 0],
        'angles': [
            {'target': [WHITE], 'samples': samples, 'tolerance': [[0, 0, 0]]},
            {'target': [WHITE], 'samples': samples, 'tolerance': [[0, 0, 0]]},
        ],
    }


def main():
    server = make_server('127.0.0.1', 8099, application)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        # Static assets for the new page.
        for path, kind in (('/lenticular.html', 'text/html'),
                           ('/lenticular-main.js', 'text/javascript'),
                           ('/lenticular-order.js', 'text/javascript')):
            status, body, content_type = get(path)
            assert status == 200 and content_type.startswith(kind), path
            assert body, path
        print('static assets OK')

        # Feasible solve.
        status, data = post('/api/lenticular', feasible_order())
        assert status == 200 and data['pass'] and data['solved'], data
        assert set(data['images']) == {'plate', 'proof0', 'proof1'}
        assert data['zip'], 'zip bundle present'
        print('solve endpoint OK, ink cells:', data['inkCells'])

        # Contradictory angles -> 422 no-solution marker.
        unsolvable = feasible_order()
        unsolvable['angles'][1]['target'] = [[0, 0, 0]]
        status, data = post('/api/lenticular', unsolvable)
        assert status == 422 and data['solvable'] is False, (status, data)
        print('no-solution returns 422 OK')

        # Imported plate proof with per-channel failure detail.
        imported = feasible_order()
        imported['plate'] = base64.b64encode(
            encode_png(1, 1, bytes([0]), color=False)).decode()
        status, data = post('/api/lenticular', imported)
        assert status == 200 and not data['pass'] and not data['solved'], data
        failure = data['angles'][0]['failures'][0]
        assert failure['cell'] == [0, 0]
        assert all(not channel['pass'] for channel in failure['channels'])
        print('import plate proof + failure report OK')

        # Bad request surfaces as 400.
        bad = feasible_order()
        del bad['angles']
        status, data = post('/api/lenticular', bad)
        assert status == 400 and 'error' in data, (status, data)
        print('validation 400 OK')

        # Original color proof endpoint still works (chart default).
        status, data = post('/api/proof', {'settings': {}})
        assert status == 200 and 'proof' in data['images'], status
        print('legacy /api/proof OK')
    finally:
        server.shutdown()
    print('all HTTP checks passed')


if __name__ == '__main__':
    main()
