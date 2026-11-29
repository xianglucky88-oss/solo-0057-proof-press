"""HTTP-level checks for the fold-over window endpoint.

Run with: python3 -I tests/test_fold_http.py
"""

import base64
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from press.server import application  # noqa: E402


class Client:
    def post(self, path, document):
        body = json.dumps(document).encode()
        environ = {
            'PATH_INFO': path,
            'REQUEST_METHOD': 'POST',
            'CONTENT_TYPE': 'application/json',
            'CONTENT_LENGTH': str(len(body)),
            'wsgi.input': io.BytesIO(body),
        }
        captured = {}

        def start(status, headers):
            captured['status'] = status
            captured['headers'] = headers

        payload = b''.join(application(environ, start))
        return captured['status'], json.loads(payload)


def pixels(width, height, rgba=(255, 255, 255, 255)):
    return base64.b64encode(bytes(rgba) * (width * height)).decode('ascii')


def order(width, height, crease, window, glue, signature, tol=3, patch=None,
          dies=None, creases=None):
    document = {
        'width': width, 'height': height,
        'pixels': pixels(width, height),
        'settings': {'cell': 2},
        'crease': crease,
        'window': {'x': window[0], 'y': window[1],
                   'width': window[2], 'height': window[3]},
        'glue': [{'x': g[0], 'y': g[1], 'width': g[2], 'height': g[3]}
                 for g in (glue if isinstance(glue, list) else [glue])],
        'signature': [list(rgb) for rgb in signature],
        'tolerance': [tol, tol, tol],
    }
    if patch is not None:
        document['patch'] = [{'x': p[0], 'y': p[1], 'width': p[2], 'height': p[3]}
                             for p in patch]
    if dies is not None:
        document['dies'] = [list(d) for d in dies]
    if creases is not None:
        document['creases'] = creases
    return document


WHITE = [250, 249, 244]
BLUE = [48, 51, 192]


class FoldEndpointTests(unittest.TestCase):
    def test_pass_returns_images_and_conditions(self):
        width, height = 24, 8
        document = order(width, height, 12, (5, 2, 3, 3), (4, 6, 2, 1),
                         [BLUE] * 9, patch=[(12, 0, 12, height)])
        status, body = Client().post('/api/fold', document)
        self.assertEqual(status, '200 OK')
        self.assertIn('images', body)
        self.assertIn('carton-0', body['images'])
        self.assertEqual(body['conditions'][0]['origin'], [0, 0])
        self.assertTrue(body['conditions'][0]['pass'])
        self.assertEqual(body['retouch']['plates'], ['C', 'M'])

    def test_geometry_failure_is_422_with_landing(self):
        width, height = 24, 8
        document = order(width, height, 12, (5, 2, 2, 2), (11, 6, 3, 1),
                         [WHITE] * 4, patch=[(12, 0, 12, height)])
        status, body = Client().post('/api/fold', document)
        self.assertEqual(status, '422 Unprocessable Entity')
        self.assertTrue(body['failures'])
        self.assertEqual(body['failures'][0]['item'], 'glue')
        self.assertIn('landing', body['failures'][0])

    def test_bad_settings_400(self):
        width, height = 24, 8
        document = order(width, height, 12, (5, 2, 2, 2), (4, 6, 2, 1),
                         [BLUE] * 4)
        document['settings'] = {'cell': 0}
        status, body = Client().post('/api/fold', document)
        self.assertEqual(status, '400 Bad Request')
        self.assertIn('error', body)

    def test_back_side_optional(self):
        width, height = 24, 8
        document = order(width, height, 12, (5, 2, 3, 3), (4, 6, 2, 1),
                         [BLUE] * 9, patch=[(12, 0, 12, height)])
        status, body = Client().post('/api/fold', document)
        self.assertEqual(status, '200 OK')

    def test_proof_endpoint_still_works(self):
        status, body = Client().post('/api/proof', {})
        self.assertEqual(status, '200 OK')
        self.assertIn('images', body)


if __name__ == '__main__':
    unittest.main()
