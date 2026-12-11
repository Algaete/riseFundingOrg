"""Immutable, bounded artifacts and a conservative monthly reservation ledger."""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import uuid

MAX_FILE = 8_000_000
MAX_TOTAL = 24_000_000
RUN_CAP = Decimal('0.10')
MONTHLY_CAP = Decimal('1.00')


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identifier(value):
    if not isinstance(value, str) or str(uuid.UUID(value)) != value or uuid.UUID(value).int == 0:
        raise ValueError('invalid-id')
    return value


def instant(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('timestamp-needs-offset')
    return result


def now():
    return datetime.now(timezone.utc)


def read_json(store, path, maximum=16384):
    item = store.read(path, maximum)
    return (json.loads(item[0]), item[1]) if item else (None, None)


def immutable(store, path, raw):
    if not store.write(path, raw, None):
        existing = store.read(path, len(raw))
        if existing is None or existing[0] != raw:
            raise ValueError('immutable-artifact-changed')


def allowed_path(name):
    return isinstance(name, str) and '..' not in Path(name).parts and bool(re.fullmatch(
        r'(?:(?:capture|round)/[A-Za-z0-9_.-]{1,180}|(?:input|plan|workflow|report|delivery)\.json)', name))


def upload_tree(store, job, directory, manifest_name):
    files = {}
    total = 0
    for path in sorted(directory.rglob('*')):
        if path.is_dir():
            continue
        name = path.relative_to(directory).as_posix()
        if path.is_symlink() or not allowed_path(name):
            raise ValueError('invalid-artifact-path')
        size = path.stat().st_size
        total += size
        if size > MAX_FILE or total > MAX_TOTAL or len(files) >= 40:
            raise ValueError('artifact-limit')
        raw = path.read_bytes()
        immutable(store, f'jobs/{job}/artifacts/{name}', raw)
        files[name] = {'bytes': len(raw), 'sha256': sha(raw)}
    if manifest_name:
        immutable(store, f'jobs/{job}/{manifest_name}', encoded({'version': 1, 'files': files}))


def download_tree(store, job, directory, manifest_name):
    manifest, _ = read_json(store, f'jobs/{job}/{manifest_name}', 32000)
    if not manifest or manifest.get('version') != 1 or not isinstance(manifest.get('files'), dict) or not 1 <= len(manifest['files']) <= 40:
        raise ValueError('invalid-artifact-manifest')
    directory.mkdir(parents=True, exist_ok=False)
    total = 0
    for name, entry in manifest['files'].items():
        size = entry.get('bytes')
        if not allowed_path(name) or type(size) is not int or not 0 <= size <= MAX_FILE:
            raise ValueError('invalid-artifact-manifest')
        total += size
        if total > MAX_TOTAL:
            raise ValueError('artifact-limit')
        item = store.read(f'jobs/{job}/artifacts/{name}', size)
        if item is None or len(item[0]) != size or sha(item[0]) != entry.get('sha256'):
            raise ValueError('artifact-changed')
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(item[0])


def reserve_month(store, job, current):
    path = 'limits/ai/' + current.strftime('%Y-%m') + '.json'
    for _ in range(5):
        ledger, etag = read_json(store, path)
        ledger = ledger or {'version': 1, 'jobs': {}}
        if ledger.get('version') != 1 or not isinstance(ledger.get('jobs'), dict):
            raise ValueError('invalid-budget-ledger')
        jobs = ledger['jobs']
        if job in jobs:
            raise ValueError('previous-paid-attempt')
        if len(jobs) >= 10 or any(Decimal(value) != RUN_CAP for value in jobs.values()) or sum((Decimal(value) for value in jobs.values()), RUN_CAP) > MONTHLY_CAP:
            raise ValueError('monthly-budget-limit')
        jobs[job] = str(RUN_CAP)
        if store.write(path, encoded(ledger), etag):
            return
    raise ValueError('budget-busy')
