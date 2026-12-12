"""One queue delivery; a durable claim precedes acquisition and any provider call."""
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'offline_ai'))
import editorial_source as flow
import cloud_artifacts as artifacts


def fingerprint():
    root = Path(__file__).parent
    return artifacts.sha(artifacts.encoded({name: artifacts.sha((root / name).read_bytes()) for name in
        ('cloud_worker.py', 'cloud_artifacts.py', 'azure_transport.py', 'requirements.txt', 'requirements.lock')}))


class Worker:
    def __init__(self, store, approval_expires, clock=artifacts.now):
        self.store, self.expiry, self.clock = store, artifacts.instant(approval_expires), clock

    def state(self, job):
        return artifacts.read_json(self.store, f'jobs/{job}/state.json')

    def approved(self, state, paid=False):
        current = self.clock()
        if current >= self.expiry or state.get('maximumRunUsd') != '0.10':
            raise ValueError('capture-approval-expired')
        if paid:
            age = current - artifacts.instant(state['approvedAtUtc'])
            if age < timedelta(minutes=-5) or age > timedelta(minutes=15) or state.get('workerSha256') != fingerprint():
                raise ValueError('capture-approval-expired-or-version-changed')

    def finish(self, state, etag, status, **updates):
        result = dict(state, status=status, updatedAtUtc=self.clock().isoformat(), **updates)
        if not self.store.write(f"jobs/{state['jobId']}/state.json", artifacts.encoded(result), etag):
            raise ValueError('capture-state-changed')

    def process(self, raw):
        # The message contains identifiers only. Source URLs, scope and approval come from private state.
        if not isinstance(raw, str) or len(raw.encode()) > 1024:
            return
        try:
            message = json.loads(raw)
            if set(message) != {'version', 'opportunityId', 'jobId', 'phase'} or message['version'] != 1 or message['phase'] not in ('capture', 'analyze'):
                return
            job, opportunity = artifacts.identifier(message['jobId']), artifacts.identifier(message['opportunityId'])
        except (ValueError, TypeError, KeyError):
            return
        state, etag = self.state(job)
        latest, _ = artifacts.read_json(self.store, f'opportunities/{opportunity}/latest.json', 1024)
        expected, claimed = ('captureQueued', 'captureProcessing') if message['phase'] == 'capture' else ('aiQueued', 'aiProcessing')
        if not state or state.get('version') != 1 or state.get('jobId') != job or state.get('opportunityId') != opportunity or latest != job or state.get('status') != expected:
            return
        state = dict(state, status=claimed, updatedAtUtc=self.clock().isoformat())
        if not self.store.write(f'jobs/{job}/state.json', artifacts.encoded(state), etag):
            return
        state, etag = self.state(job)
        # A redelivery sees Processing or a terminal state and never resumes the attempt.
        with tempfile.TemporaryDirectory(prefix='editorial-') as temporary:
            directory = Path(temporary) / 'workflow'
            paid_reserved = False
            try:
                self.approved(state, paid=message['phase'] == 'analyze')
                if message['phase'] == 'capture':
                    self.capture(state, etag, directory)
                    return
                artifacts.download_tree(self.store, job, directory, 'capture-manifest.json')
                workflow, _, plan = flow.verify(directory)
                if workflow['status'] != 'ready' or workflow['workflowSha256'] != state['workflowSha256'] or Decimal(plan['reservedUsd']) > artifacts.RUN_CAP:
                    raise ValueError('capture-plan-changed')
                artifacts.reserve_month(self.store, job, self.clock())
                paid_reserved = True
                with self.durable_provider(state, directory, plan):
                    result = flow.run(directory, state['workflowSha256'])
                if result['status'] != 'delivered-for-editorial-review':
                    raise ValueError('provider-failed-or-uncertain')
                artifacts.upload_tree(self.store, job, directory, 'result-manifest.json')
                # Reconstruct the report from the immutable responses before making it available.
                flow.delivered(directory)
                run = flow.read(directory / 'round/run.json')
                cost = sum((Decimal(row['costUsdUpperEstimate']) for row in run['results']), Decimal(0))
                self.finish(state, etag, 'completed', costUsdUpperEstimate=str(cost), errorCode=None)
            except Exception as error:
                # Do not log exception text: it may contain provider data, URLs or credentials.
                safe_codes = {'monthly-budget-limit': 'capture-monthly-limit',
                    'capture-approval-expired': 'capture-disabled',
                    'capture-approval-expired-or-version-changed': 'capture-plan-changed',
                    'capture-plan-changed': 'capture-plan-changed'}
                code = safe_codes.get(str(error), 'capture-stopped') if isinstance(error, ValueError) else 'capture-stopped'
                try:
                    if directory.exists():
                        artifacts.upload_tree(self.store, job, directory, None)
                    self.finish(state, etag, 'uncertain' if paid_reserved else 'failed',
                                errorCode='capture-paid-attempt-uncertain' if paid_reserved else code)
                except Exception:
                    # The durable Processing claim remains; an operator can close it after the replica timeout.
                    print(json.dumps({'jobId': job, 'status': 'state-unavailable-no-retry'}), flush=True)

    def capture(self, state, etag, directory):
        previous = None
        previous_id = state.get('previousJobId')
        if previous_id:
            artifacts.identifier(previous_id)
            prior, _ = self.state(previous_id)
            if prior and prior.get('status') == 'completed' and not prior.get('reused') and prior.get('opportunityId') == state['opportunityId'] and prior.get('sourceUrl') == state['sourceUrl'] and prior.get('workerSha256') == fingerprint():
                previous = directory.parent / 'previous'
                artifacts.download_tree(self.store, previous_id, previous, 'result-manifest.json')
                flow.delivered(previous)
        fields = ['cashMax', 'currency', 'closeDate']
        geography = {}
        for key, field in [('applicantCountry', 'applicantCountryEligible'), ('projectCountry', 'projectCountryEligible')]:
            if state.get(key):
                geography[key] = state[key]
                fields.append(field)
        workflow = flow.prepare(state['sourceUrl'], 'opportunity-' + state['opportunityId'].replace('-', ''),
            state['scope'], fields, geography, directory, '0.10', previous)
        plan = flow.read(directory / 'plan.json')
        reused = workflow['status'] == 'unchanged'
        if reused:
            result = flow.run(directory, workflow['workflowSha256'])
            if result['providerCalls'] != 0:
                raise ValueError('unexpected-provider-call')
            (directory / 'report.json').write_bytes((previous / 'report.json').read_bytes())
        artifacts.upload_tree(self.store, state['jobId'], directory, 'capture-manifest.json')
        self.finish(state, etag, 'completed' if reused else 'ready', workflowSha256=workflow['workflowSha256'],
            workerSha256=fingerprint(), reservedUsd=plan['reservedUsd'], reused=reused,
            costUsdUpperEstimate='0' if reused else None, errorCode=None)

    @contextmanager
    def durable_provider(self, state, directory, plan):
        save, send = flow.base.save, flow.base.send_request
        job = state['jobId']
        attempts = {f"round/{request['id']}.attempt.json": request for request in plan['jobs']}
        pending_request = None

        def durable_save(path, value):
            nonlocal pending_request
            save(path, value)
            relative = path.relative_to(directory).as_posix()
            if not artifacts.allowed_path(relative):
                raise ValueError('invalid-artifact-path')
            artifacts.immutable(self.store, f'jobs/{job}/artifacts/{relative}', path.read_bytes())
            if relative in attempts:
                if pending_request is not None:
                    raise ValueError('previous-attempt-not-consumed')
                pending_request = attempts[relative]

        def durable_send(body, key, organization):
            nonlocal pending_request
            current, _ = self.state(job)
            if not current or current.get('status') != 'aiProcessing' or current.get('workflowSha256') != state['workflowSha256']:
                raise ValueError('capture-state-changed')
            self.approved(current, paid=True)
            # Two readings can have identical bodies. Bind each response to the
            # durable attempt just written, never to the first matching hash.
            request = pending_request
            if request is None or request['requestSha256'] != artifacts.sha(body):
                raise ValueError('request-does-not-match-pending-attempt')
            attempt_path = f"round/{request['id']}.attempt.json"
            attempt = self.store.read(f'jobs/{job}/artifacts/{attempt_path}', 32000)
            if attempt is None or attempt[0] != (directory / attempt_path).read_bytes():
                raise ValueError('attempt-not-durable')
            pending_request = None
            try:
                raw = send(body, key, organization)
            except (OSError, ValueError) as error:
                # Preserve only bounded transport metadata, never the response body,
                # exception message, request URL, credentials or arbitrary headers.
                diagnostic = {'kind': 'http' if isinstance(error, urllib.error.HTTPError) else
                              'network' if isinstance(error, OSError) else 'protocol'}
                if isinstance(error, urllib.error.HTTPError):
                    diagnostic['status'] = error.code
                    retry = error.headers.get('Retry-After', '') if error.headers else ''
                    if retry.isascii() and retry.isdigit() and len(retry) <= 5:
                        diagnostic['retryAfterSeconds'] = min(int(retry), 86400)
                artifacts.immutable(self.store, f"jobs/{job}/artifacts/round/{request['id']}.transport.json", artifacts.encoded(diagnostic))
                raise
            # Persist the raw provider response BEFORE parsing and before the next call.
            artifacts.immutable(self.store, f"jobs/{job}/artifacts/round/{request['id']}.response.json", raw)
            return raw

        flow.base.save, flow.base.send_request = durable_save, durable_send
        try:
            yield
        finally:
            flow.base.save, flow.base.send_request = save, send
