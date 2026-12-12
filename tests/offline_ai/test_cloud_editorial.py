import io
import json
import os
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import uuid
import urllib.error
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/editorial_worker'))
import cloud_artifacts as a
from cloud_worker import Worker, flow, fingerprint
import source_capture

HTML = b'<main><h1>Current grant</h1><p>Organizations registered in Spain cannot apply. Projects implemented in Kenya may apply with a local partner.</p></main>'
ROBOTS = b'User-agent: *\nDisallow: /admin\n'


class MemoryStore:
    def __init__(self):
        self.data = {}
        self.sequence = 0
        self.lock = threading.Lock()
        self.fail_attempt = False

    def read(self, path, maximum):
        result = self.data.get(path)
        if result and len(result[0]) > maximum: raise ValueError('size')
        return result

    def write(self, path, raw, etag):
        with self.lock:
            if self.fail_attempt and path.endswith('.attempt.json'): raise OSError('storage unavailable')
            current = self.data.get(path)
            if (None if current is None else current[1]) != etag: return False
            self.sequence += 1
            self.data[path] = raw, str(self.sequence)
            return True


class CloudEditorialTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.clock = datetime.now(timezone.utc)
        self.worker = Worker(self.store, (self.clock + timedelta(days=1)).isoformat(), lambda: self.clock)
        self.opportunity = str(uuid.uuid4())

    def create(self, previous=None, **changes):
        job = str(uuid.uuid4())
        state = dict(version=1, jobId=job, opportunityId=self.opportunity, actorId=str(uuid.uuid4()),
            sourceUrl='https://example.org/grants/', baseETag='"0000000000000001"', contentVersion=1,
            scope='Current grant only.', applicantCountry='ES', projectCountry='KE', status='captureQueued',
            createdAtUtc=self.clock.isoformat(), updatedAtUtc=self.clock.isoformat(), maximumRunUsd='0.10',
            previousJobId=previous, reused=False)
        state.update(changes)
        self.store.write(f'jobs/{job}/state.json', a.encoded(state), None)
        latest = self.store.read(f'opportunities/{self.opportunity}/latest.json', 1024)
        self.store.write(f'opportunities/{self.opportunity}/latest.json', a.encoded(job), latest[1] if latest else None)
        return job

    def state(self, job): return self.worker.state(job)[0]
    def message(self, job, phase='capture'):
        return json.dumps(dict(version=1, opportunityId=self.opportunity, jobId=job, phase=phase))
    def change(self, job, **updates):
        state, etag = self.worker.state(job)
        self.store.write(f'jobs/{job}/state.json', a.encoded(dict(state, **updates)), etag)
    def fetch(self, url, limit, mime):
        raw = ROBOTS if url.endswith('/robots.txt') else HTML
        return raw, dict(url=url, status=200, contentType=mime, bytes=len(raw), sha256=a.sha(raw), peerAddress='8.8.8.8')
    def capture(self, job):
        with patch.object(source_capture, 'get', side_effect=self.fetch), patch.object(source_capture.time, 'sleep'):
            self.worker.process(self.message(job))
    def response(self):
        prediction = {'action': 'review', 'fields': {field: {'claims': []} for field in
            ['cashMax', 'currency', 'closeDate', 'applicantCountryEligible', 'projectCountryEligible']}}
        return a.encoded(dict(model=flow.extraction.claims.MODEL, status='completed', service_tier='default', error=None,
            usage=dict(input_tokens=100, output_tokens=40, total_tokens=140),
            output=[dict(type='message', role='assistant', status='completed', content=[dict(type='output_text', text=json.dumps(prediction))])]))
    def approve(self, job): self.change(job, status='aiQueued', approvedAtUtc=self.clock.isoformat(), approvedBy=str(uuid.uuid4()))
    def analyze(self, job, send=None):
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'synthetic-' + 'x' * 30}), patch.object(flow.base, 'send_request', side_effect=send or (lambda *_: self.response())) as sender, redirect_stdout(io.StringIO()):
            self.worker.process(self.message(job, 'analyze'))
        return sender.call_count

    def test_capture_then_explicit_approval_persists_raw_responses_and_replays_report(self):
        job = self.create()
        with patch.object(flow.base, 'send_request') as send:
            self.capture(job)
            self.worker.process(self.message(job, 'analyze'))
            send.assert_not_called()
        self.assertEqual('ready', self.state(job)['status'])
        self.approve(job)
        def provider(*_):
            self.assertIn('limits/ai/' + self.clock.strftime('%Y-%m') + '.json', self.store.data)
            self.assertTrue(any(name.endswith('.attempt.json') for name in self.store.data))
            return self.response()
        self.assertEqual(2, self.analyze(job, provider))
        self.assertEqual('completed', self.state(job)['status'])
        self.assertEqual(2, sum(name.endswith('.response.json') for name in self.store.data))
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)/'replay'
            a.download_tree(self.store, job, directory, 'result-manifest.json')
            self.assertEqual('editorial-extraction', flow.delivered(directory)[3]['origin'])
        self.assertEqual(0, self.analyze(job))

    def test_redeliveries_and_concurrent_claims_never_repeat_acquisition_or_ai(self):
        job = self.create()
        with patch.object(source_capture, 'get', side_effect=self.fetch) as get, patch.object(source_capture.time, 'sleep'):
            threads = [threading.Thread(target=self.worker.process, args=(self.message(job),)) for _ in range(5)]
            for thread in threads: thread.start()
            for thread in threads: thread.join()
            self.assertEqual(2, get.call_count)
        self.approve(job)
        self.assertEqual(2, self.analyze(job))
        for _ in range(3): self.assertEqual(0, self.analyze(job))

    def test_identical_request_bodies_keep_distinct_provider_responses_under_each_attempt(self):
        job = self.create(); self.capture(job); self.approve(job)
        plan, _ = a.read_json(self.store, f'jobs/{job}/artifacts/plan.json')
        self.assertEqual(plan['jobs'][0]['requestSha256'], plan['jobs'][1]['requestSha256'])
        responses = [a.encoded(dict(json.loads(self.response()), id='synthetic-response-' + str(i))) for i in range(2)]
        sent = []
        def provider(body, *_):
            attempt = plan['jobs'][len(sent)]
            self.assertIn(f"jobs/{job}/artifacts/round/{attempt['id']}.attempt.json", self.store.data)
            if sent:
                self.assertEqual(responses[0], self.store.data[f"jobs/{job}/artifacts/round/{plan['jobs'][0]['id']}.response.json"][0])
            sent.append(body)
            return responses[len(sent)-1]
        self.assertEqual(2, self.analyze(job, provider))
        self.assertEqual(sent[0], sent[1])
        self.assertEqual('completed', self.state(job)['status'])
        for attempt, raw in zip(plan['jobs'], responses):
            self.assertEqual(raw, self.store.data[f"jobs/{job}/artifacts/round/{attempt['id']}.response.json"][0])
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)/'replay'
            a.download_tree(self.store, job, directory, 'result-manifest.json')
            flow.delivered(directory)
        self.assertEqual(0, self.analyze(job))

    def test_unchanged_source_reuses_completed_primary_without_monthly_reservation(self):
        first = self.create(); self.capture(first); self.approve(first); self.analyze(first)
        second = self.create(previous=first)
        with patch.object(flow.base, 'send_request') as send:
            self.capture(second); send.assert_not_called()
        self.assertEqual('completed', self.state(second)['status']); self.assertTrue(self.state(second)['reused'])
        self.assertEqual('0', self.state(second)['costUsdUpperEstimate'])
        ledger, _ = a.read_json(self.store, 'limits/ai/' + self.clock.strftime('%Y-%m') + '.json')
        self.assertEqual({first: '0.10'}, ledger['jobs'])

    def test_changed_scope_cannot_reuse_previous_paid_result(self):
        first = self.create(); self.capture(first); self.approve(first); self.analyze(first)
        second = self.create(previous=first, scope='Next grant only.')
        self.capture(second)
        self.assertEqual('ready', self.state(second)['status']); self.assertFalse(self.state(second)['reused'])

    def test_timeout_retains_budget_and_cannot_be_redelivered(self):
        job = self.create(); self.capture(job); self.approve(job)
        def timeout(*_): raise TimeoutError('never print this provider detail')
        self.assertEqual(1, self.analyze(job, timeout)); self.assertEqual('uncertain', self.state(job)['status'])
        self.assertEqual(0, self.analyze(job)); self.assertNotIn('provider detail', json.dumps(self.state(job)))
        ledger, _ = a.read_json(self.store, 'limits/ai/' + self.clock.strftime('%Y-%m') + '.json')
        self.assertEqual('0.10', ledger['jobs'][job])

    def test_failure_to_persist_attempt_prevents_provider_request(self):
        job = self.create(); self.capture(job); self.approve(job); self.store.fail_attempt = True
        self.assertEqual(0, self.analyze(job)); self.assertIn(self.state(job)['status'], ('uncertain', 'aiProcessing'))

    def test_modified_capture_expired_approval_or_changed_worker_prevents_spend(self):
        for scenario in ['artifact', 'approval', 'worker']:
            with self.subTest(scenario=scenario):
                self.setUp(); job = self.create(); self.capture(job); self.approve(job)
                if scenario == 'artifact': self.store.data[f'jobs/{job}/artifacts/capture/source.txt'] = (b'changed', 'tampered')
                if scenario == 'approval': self.change(job, approvedAtUtc=(self.clock-timedelta(minutes=16)).isoformat())
                if scenario == 'worker': self.change(job, workerSha256='0'*64)
                self.assertEqual(0, self.analyze(job)); self.assertEqual('failed', self.state(job)['status'])
                self.assertFalse(any(key.startswith('limits/ai/') for key in self.store.data))

    def test_http_failure_records_safe_status_without_secrets_or_automatic_retry(self):
        job = self.create(); self.capture(job); self.approve(job)
        def fail(*_):
            raise urllib.error.HTTPError('https://api.openai.com/v1/responses', 429,
                'sensitive-provider-message', {'Retry-After': '3', 'Authorization': 'sensitive-token'}, None)
        self.assertEqual(1, self.analyze(job, fail))
        self.assertEqual('uncertain', self.state(job)['status'])
        diagnostics = [json.loads(value[0]) for key, value in self.store.data.items() if key.endswith('.transport.json')]
        self.assertEqual([{'kind': 'http', 'status': 429, 'retryAfterSeconds': 3}], diagnostics)
        self.assertNotIn(b'sensitive', b''.join(value[0] for value in self.store.data.values()))
        self.assertEqual(0, self.analyze(job, fail))

    def test_monthly_budget_is_atomic_across_jobs_and_retains_all_reservations(self):
        results = []
        def reserve():
            try: a.reserve_month(self.store, str(uuid.uuid4()), self.clock); results.append(True)
            except ValueError: results.append(False)
        threads = [threading.Thread(target=reserve) for _ in range(30)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(10, sum(results))
        ledger, _ = a.read_json(self.store, 'limits/ai/'+self.clock.strftime('%Y-%m')+'.json')
        self.assertEqual(10, len(ledger['jobs']))
        with self.assertRaises(ValueError): a.reserve_month(self.store, next(iter(ledger['jobs'])), self.clock)

    def test_invalid_messages_and_wrong_latest_pointer_do_not_fetch_or_spend(self):
        job = self.create(); self.create()
        with patch.object(source_capture, 'get') as get, patch.object(flow.base, 'send_request') as send:
            for raw in ['{}', '[]', 'x'*2000, self.message(job), self.message(job).replace('capture', 'unknown')]: self.worker.process(raw)
            get.assert_not_called(); send.assert_not_called()

    def test_archive_traversal_tampering_and_size_are_rejected(self):
        for name in ['../evil', '/root/file', 'capture/../../evil', 'round/a/b.json', 'code.py']:
            self.assertFalse(a.allowed_path(name))
        job = self.create(); self.capture(job)
        self.store.data[f'jobs/{job}/artifacts/plan.json'] = (b'changed', 'new')
        with tempfile.TemporaryDirectory() as temp, self.assertRaises(ValueError):
            a.download_tree(self.store, job, Path(temp)/'capture', 'capture-manifest.json')


if __name__ == '__main__': unittest.main()
