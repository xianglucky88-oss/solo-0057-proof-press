"""In-memory batch store keyed by a delivery-order token.

The delivery order is held server-side so the crew can post a short record of
the directions and cleanings they actually used without re-sending artwork.
"""

import hashlib
import json
import threading

_BATCHES = {}
_LOCK = threading.Lock()
_LIMIT = 32


def token(document):
    payload = json.dumps(document, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(payload).hexdigest()[:24]


def store(document, delivery):
    key = token(document)
    with _LOCK:
        _BATCHES[key] = delivery
        while len(_BATCHES) > _LIMIT:
            _BATCHES.pop(next(iter(_BATCHES)))
    return key


def load(key):
    with _LOCK:
        return _BATCHES.get(key)
