"""End-to-end HTTP checks for /api/repro using the in-process WSGI app."""
import base64
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from press.png import encode_png
from press.server import application
from press.repro import build_direct, simulate, PLATES
from press.paper import PAPERS


class FakeEnviron:
    def __init__(self, payload):
        body = json.dumps(payload).encode()
        self._body = body
        self.environ = {
            'PATH_INFO': '/api/repro',
            'REQUEST_METHOD': 'POST',
            'CONTENT_TYPE': 'application/json',
            'CONTENT_LENGTH': str(len(body)),
            'wsgi.input': _Reader(body),
        }

    def __getitem__(self, key):
        return self.environ[key]


class _Reader:
    def __init__(self, body):
        self.body = body

    def read(self, length):
        return self.body[:length]


def call(payload):
    started = {}

    def start(status, headers):
        started['status'] = status
        started['headers'] = headers

    chunks = application(FakeEnviron(payload).environ, start)
    body = b''.join(chunks)
    return started['status'], json.loads(body)


def gray_b64(plane, w, h):
    return base64.b64encode(encode_png(w, h, plane, color=False)).decode()


def rgb_b64(rgb, w, h):
    return base64.b64encode(encode_png(w, h, rgb)).decode()


def make_payload(planes, proof_rgb, w, h, **overrides):
    settings = {
        'paper': 'white',
        'offsets': [[0, 0]] * 4,
        'direction': 'right',
        'ratios': [0.1, 0.2, 0.15, 0.25],
        'ink_limit': 400,
    }
    settings.update(overrides)
    return {
        'plate_c': gray_b64(planes[0], w, h),
        'plate_m': gray_b64(planes[1], w, h),
        'plate_y': gray_b64(planes[2], w, h),
        'plate_k': gray_b64(planes[3], w, h),
        'proof': rgb_b64(proof_rgb, w, h),
        'settings': settings,
    }


def test_retain_verdict():
    w, h = 24, 16
    planes = [bytearray((x * 9 + i * 40) % 220 for y in range(h) for x in range(w))
              for i in range(4)]
    ratios = (0.1, 0.2, 0.15, 0.25)
    direct = build_direct(planes, w, h, [[0, 0]] * 4)
    proof, _, _ = simulate(direct, ratios, w, h, 'right', PAPERS['white'])
    status, data = call(make_payload(planes, proof, w, h))
    assert status == '200 OK', data
    assert data['verdict'] == 'retain', data
    assert 'retained_proof' in data['images']
    print('PASS HTTP retain verdict')


def test_remake_verdict_and_bundle():
    w, h = 28, 18
    planes = [bytearray((x * 7 + i * 50) % 230 for y in range(h) for x in range(w))
              for i in range(4)]
    direct = build_direct(planes, w, h, [[0, 0]] * 4)
    proof, _, _ = simulate(direct, (0.0,) * 4, w, h, 'right', PAPERS['white'])
    corrupted = [bytearray(p) for p in planes]
    corrupted[1] = bytearray(w * h)  # damage M
    status, data = call(make_payload(corrupted, proof, w, h, ratios=[0, 0, 0, 0]))
    assert status == '200 OK', data
    assert data['verdict'] == 'remake', data
    assert data['remade_plate'] == 'M'
    assert data['plate_png']
    bundle = data['recompute']
    record = json.loads(bundle['record_json'])
    assert record['width'] == w and len(record['plates']) == 4
    assert record['plates'][1]['remade'] is True
    assert record['plates'][1]['offset'] == [0, 0]
    # The recompute script must run standalone and reproduce the composite.
    with tempfile.TemporaryDirectory() as tmp:
        record_path = os.path.join(tmp, 'bundle.json')
        script_path = os.path.join(tmp, 'recompute.py')
        out_path = os.path.join(tmp, 'out.png')
        with open(record_path, 'w') as f:
            json.dump(record, f)
        with open(script_path, 'w') as f:
            f.write(bundle['script'])
        import subprocess
        run = subprocess.run(
            [sys.executable, '-I', script_path, record_path, out_path],
            capture_output=True, text=True)
        assert run.returncode == 0, run.stderr
        assert os.path.getsize(out_path) > 8
        assert 'Peak total ink' in run.stdout
    print('PASS HTTP remake verdict + standalone recompute bundle')


def test_impossible_verdict():
    w = h = 2
    blank = [bytearray(w * h) for _ in range(4)]
    proof = bytearray([0, 255, 255] * (w * h))
    status, data = call(make_payload(blank, proof, w, h,
                                     ratios=[0, 0, 0, 0], ink_limit=1))
    assert status == '200 OK', data
    assert data['verdict'] == 'impossible', data
    assert data['block'] and data['failure']
    print('PASS HTTP impossible verdict with blocking pixel')


def test_bad_requests():
    w = h = 4
    planes = [bytearray(w * h) for _ in range(4)]
    proof = bytearray([128] * (w * h * 3))
    payload = make_payload(planes, proof, w, h)
    payload['settings']['ratios'] = [0.9, 0, 0, 0]
    status, data = call(payload)
    assert status == '400 Bad Request' and 'ratios' in data['error'], data

    payload = make_payload(planes, proof, w, h)
    payload['settings']['direction'] = 'sideways'
    status, data = call(payload)
    assert status == '400 Bad Request' and 'direction' in data['error'], data

    payload = make_payload(planes, proof, w, h)
    payload['settings']['paper'] = 'neon'
    status, data = call(payload)
    assert status == '400 Bad Request' and 'paper' in data['error'], data
    print('PASS HTTP validation rejects bad settings')


def test_size_mismatch_rejected():
    w, h = 4, 4
    planes = [bytearray(w * h) for _ in range(4)]
    proof = bytearray([128] * (3 * 3 * 3))
    payload = make_payload(planes, proof, w, h)
    payload['proof'] = rgb_b64(proof, 3, 3)
    status, data = call(payload)
    assert status == '400 Bad Request' and 'match' in data['error'], data
    print('PASS HTTP size mismatch rejected')


if __name__ == '__main__':
    test_retain_verdict()
    test_remake_verdict_and_bundle()
    test_impossible_verdict()
    test_bad_requests()
    test_size_mismatch_rejected()
    print('ALL HTTP TESTS PASSED')
