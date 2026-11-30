"""On-disk storage for calibration records and confirmed proof jobs.

Records and jobs are plain JSON files keyed by deterministic hashes, so
the same input always receives the same identifier.  A job keeps the full
proof payload that was delivered; later calibration changes never rewrite
a stored plate set, so a job confirmed under an old record can still be
retrieved exactly as it was made.
"""
import hashlib
import json
import os
from pathlib import Path

from .calibration import Calibration

ID_CHARS = 16


class Store:
    def __init__(self, root=None):
        base = Path(root or os.environ.get('PROOF_PRESS_DATA',
                                           Path(__file__).resolve().parent.parent / 'data'))
        self.records_dir = base / 'calibrations'
        self.jobs_dir = base / 'jobs'
        self.records_dir.mkdir(parents=True, exist_ok=True)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def digest(document):
        canonical = json.dumps(document, sort_keys=True, separators=(',', ':'))
        return hashlib.sha256(canonical.encode()).hexdigest()[:ID_CHARS]

    def save_calibration(self, document):
        record_id = self.digest(document)
        calibration = Calibration.parse(document, record_id)
        target = self.records_dir / f'{record_id}.json'
        if not target.exists():
            target.write_text(json.dumps(
                calibration.as_document(), indent=2, ensure_ascii=False))
        return record_id, calibration

    def list_calibrations(self):
        items = []
        for path in sorted(self.records_dir.glob('*.json')):
            document = json.loads(path.read_text())
            items.append({key: document[key] for key in ('id', 'paper', 'blank')})
        return items

    def get_calibration(self, record_id):
        path = self._record_path(record_id)
        if not path.exists():
            raise KeyError('Unknown calibration record.')
        return Calibration.parse(json.loads(path.read_text()), record_id)

    def save_job(self, output):
        record = {key: value for key, value in output.items() if key != 'job'}
        job_id = self.digest(record)
        target = self.jobs_dir / f'{job_id}.json'
        if not target.exists():
            target.write_text(json.dumps(record, separators=(',', ':')))
        return job_id

    def list_jobs(self):
        items = []
        for path in sorted(self.jobs_dir.glob('*.json')):
            document = json.loads(path.read_text())
            items.append({
                'id': path.stem,
                'calibration': document.get('calibration'),
                'images': sorted(document['images']),
            })
        return items

    def get_job(self, job_id):
        path = self._job_path(job_id)
        if not path.exists():
            raise KeyError('Unknown proof job.')
        document = json.loads(path.read_text())
        document['id'] = path.stem
        return document

    def _record_path(self, record_id):
        self._check_id(record_id)
        return self.records_dir / f'{record_id}.json'

    def _job_path(self, job_id):
        self._check_id(job_id)
        return self.jobs_dir / f'{job_id}.json'

    @staticmethod
    def _check_id(identifier):
        if not isinstance(identifier, str) or len(identifier) != ID_CHARS \
                or any(char not in '0123456789abcdef' for char in identifier):
            raise KeyError('Unknown identifier.')
