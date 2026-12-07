import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/offline_ai"))
import editorial_extraction as e


class EditorialExtractionTests(unittest.TestCase):
    def setUp(self):
        self.package = e.prepare(
            '🧪 Synthetic source. Organizations registered in Spain cannot apply. Projects in Kenya may apply with a local partner.\r\n'.encode(),
            'new-source', 'https://example.invalid/fund', 'The current grant; geographic admission only.',
            ['applicantCountryEligible', 'projectCountryEligible'], {'applicantCountry': 'ES', 'projectCountry': 'KE'})

    def prediction(self):
        case = self.package['case']
        return {'action': 'review', 'fields': {name: {'claims': [{
            'value': name == 'projectCountryEligible', 'scope': 'requested', 'scopeReason': 'Explicit country rule.',
            'citations': e.claims.evidence_blocks.allowed_ids(case),
            'countryCode': case['geographyContext'][e.claims.geography_policy.CONTEXT_KEYS[name]],
            'geographyDimension': e.claims.geography_policy.DIMENSIONS[name], 'ruleBasis': 'named_country',
            'conditions': ['A local partner is required.'] if name == 'projectCountryEligible' else [],
        }]} for name in case['fields']}}

    def response(self, prediction=None):
        return e.base.encoded({'model': e.claims.MODEL, 'status': 'completed', 'service_tier': 'default', 'error': None,
            'usage': {'input_tokens': 100, 'output_tokens': 40, 'total_tokens': 140},
            'output': [{'type': 'message', 'role': 'assistant', 'status': 'completed',
                        'content': [{'type': 'output_text', 'text': json.dumps(prediction or self.prediction())}]}]})

    def run_mock(self, out, responses=None):
        plan = e.plan(self.package)
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'synthetic-' + 'x' * 30}), patch.object(e.base, 'send_request', side_effect=responses or [self.response(), self.response()]) as send:
            result = e.run(self.package, plan, out, plan['planSha256'])
        return plan, result, send

    def test_new_source_needs_no_expected_answers_and_preserves_text_and_countries(self):
        with patch.object(e.base, 'send_request') as send:
            plan = e.plan(self.package)
            self.assertEqual(2, len(plan['jobs']))
            self.assertLess(float(plan['reservedUsd']), 1)
            self.assertEqual(['forward', 'reverse'], [j['order'] for j in plan['jobs']])
            self.assertNotIn('references', json.dumps(plan))
            self.assertNotIn('expected', json.dumps(plan))
            self.assertEqual('ES', self.package['case']['geographyContext']['applicantCountry'])
            self.assertIn('🧪', self.package['case']['segments'][0]['text'])
            self.assertIn('\r\n', self.package['case']['segments'][0]['text'])
            send.assert_not_called()

    def test_reference_answers_cannot_enter_the_editorial_input(self):
        for location in ['package', 'case']:
            value = copy.deepcopy(self.package)
            (value if location == 'package' else value['case'])['expected'] = {'applicantCountryEligible': True}
            with self.subTest(location=location), self.assertRaises(ValueError): e.plan(value)

    def test_missing_countries_and_unrequested_country_context_are_rejected(self):
        for geo in [None, {}, {'applicantCountry': 'ES'}, {'applicantCountry': 'ZZ', 'projectCountry': 'KE'}]:
            with self.subTest(geo=geo), self.assertRaises(ValueError):
                e.prepare(b'Source', 'source', 'https://example.invalid/fund', 'Grant', ['applicantCountryEligible', 'projectCountryEligible'], geo)
        with self.assertRaises(ValueError):
            e.prepare(b'Source', 'source', 'https://example.invalid/fund', 'Grant', ['currency'], {'applicantCountry': 'ES'})

    def test_scope_source_country_model_and_policy_changes_invalidate_a_frozen_plan(self):
        plan = e.plan(self.package)
        for key, value in [('requestedScope', 'A different grant'), ('sourceUrl', 'https://example.invalid/other')]:
            changed = copy.deepcopy(self.package); changed['case'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError): e.verify_plan(changed, plan)
        changed = copy.deepcopy(self.package); changed['case']['geographyContext']['applicantCountry'] = 'BR'
        with self.assertRaises(ValueError): e.verify_plan(changed, plan)
        for key, value in [('MODEL', 'different-model'), ('PROMPT', e.claims.PROMPT + ' changed')]:
            with patch.object(e.claims, key, value), self.assertRaises(ValueError): e.verify_plan(self.package, plan)
        changed = copy.deepcopy(self.package); changed['case']['segments'][0]['text'] += ' changed'
        with self.assertRaises(ValueError): e.plan(changed)

    def test_budget_and_exact_approval_are_checked_before_io(self):
        for limit in ['0', '-1', '1.01', 'NaN', 'Infinity', '0.0000001']:
            with self.subTest(limit=limit), self.assertRaises(ValueError): e.plan(self.package, limit)
        with tempfile.TemporaryDirectory() as tmp, patch.object(e.base, 'send_request') as send:
            out = Path(tmp) / 'not-created'
            with self.assertRaises(ValueError): e.run(self.package, e.plan(self.package), out, 'wrong-approval')
            self.assertFalse(out.exists()); send.assert_not_called()

    def test_two_responses_export_citations_conditions_and_false_without_any_score(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'round'; plan, result, send = self.run_mock(out)
            self.assertTrue(result['complete']); self.assertEqual(2, send.call_count)
            with patch.object(e.base, 'send_request') as send:
                report = e.export(out); send.assert_not_called()
            self.assertEqual('editorial-extraction', report['origin'])
            self.assertEqual(plan['planSha256'], report['planSha256'])
            self.assertIs(False, report['fields']['applicantCountryEligible']['value'])
            self.assertEqual('known', report['fields']['applicantCountryEligible']['status'])
            self.assertEqual(['A local partner is required.'], report['fields']['projectCountryEligible']['claims'][0]['conditions'])
            self.assertEqual(self.package['case']['segments'][0]['text'], report['fields']['projectCountryEligible']['claims'][0]['citations'][0]['quote'])
            for forbidden in ['referencePass', 'fieldMatches', 'accuracy', 'expected']:
                self.assertNotIn(forbidden, json.dumps(report))
            with patch.dict(os.environ, {'OPENAI_API_KEY': 'synthetic-' + 'x' * 30}), patch.object(e.base, 'send_request') as send:
                with self.assertRaises(FileExistsError): e.run(self.package, plan, out, plan['planSha256'])
                send.assert_not_called()

    def test_attempt_and_reservation_exist_before_timeout_and_no_second_call_occurs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'round'
            def timeout(*_):
                self.assertTrue((out / 'reservation.json').is_file())
                self.assertTrue((out / 'new-source__forward.attempt.json').is_file())
                raise TimeoutError('private-provider-detail-must-not-be-recorded')
            _, result, send = self.run_mock(out, timeout)
            self.assertFalse(result['complete']); self.assertEqual(1, send.call_count)
            self.assertEqual(e.plan(self.package)['reservedUsd'], result['reservedUsd'])
            self.assertNotIn('private-provider-detail', (out / 'run.json').read_text())
            with self.assertRaises(ValueError): e.export(out)

    def test_export_rejects_changed_raw_response_attempt_and_reservation(self):
        for name in ['raw', 'attempt', 'reservation']:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / 'round'; self.run_mock(out)
                if name == 'raw':
                    (out / 'new-source__forward.response.json').write_text('{}')
                else:
                    file = out / ('new-source__forward.attempt.json' if name == 'attempt' else 'reservation.json')
                    value = e.base.read_json(file); value['requestSha256' if name == 'attempt' else 'runCapUsd'] = 'changed'
                    file.write_text(json.dumps(value))
                with self.assertRaises((ValueError, ArithmeticError)): e.export(out)

    def test_invalid_field_stays_held_without_discarding_other_fields(self):
        bad = self.prediction(); bad['fields']['applicantCountryEligible']['claims'][0]['citations'] = ['unknown-id']
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'round'; _, result, _ = self.run_mock(out, [self.response(bad), self.response()])
            self.assertTrue(result['complete'])
            report = e.export(out)
            self.assertEqual('hold', report['fields']['applicantCountryEligible']['status'])
            self.assertEqual('known', report['fields']['projectCountryEligible']['status'])

    def test_rejects_invalid_source_format_size_url_and_legacy_geography(self):
        for raw in [b'', b'\xff', b'\x00', b'\xef\xbb\xbftext', b'x' * (e.MAX_INPUT_BYTES + 1)]:
            with self.subTest(rawLength=len(raw)), self.assertRaises((ValueError, UnicodeError)):
                e.prepare(raw, 'source', 'https://example.invalid/fund', 'Grant', ['currency'])
        for url in ['http://example.invalid', 'https://user:secret@example.invalid', 'https://example.invalid/#fragment', 'https://example.invalid/\npath', 'https://example.invalid/a b']:
            with self.assertRaises(ValueError): e.prepare(b'Text', 'source', url, 'Grant', ['currency'])
        with self.assertRaises(ValueError): e.prepare(b'Text', 'source', 'https://example.invalid', 'Grant', ['eligibleForChile'])
        with self.assertRaises(ValueError): e.prepare(b'Text', 'source', 'https://example.invalid', '   ', ['currency'])


if __name__ == '__main__': unittest.main()
