import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/offline_ai'))
import editorial_source as flow
import source_capture as capture
import source_html as html
import source_robots as robots

URL = 'https://example.org/grants/'
TEXT = 'Organizations registered in Spain cannot apply. Projects implemented in Kenya are eligible with a local partner.'
HTML = ('<html><head><title>Grant test</title></head><body><nav>Navigation</nav><main><h1>Current grant</h1><p>' + TEXT + '</p></main></body></html>').encode()
ROBOTS = b'User-agent: *\nDisallow: /admin\nCrawl-delay: 2\n'


def receipt(url, raw, mime):
    return raw, {'url': url, 'status': 200, 'contentType': mime, 'bytes': len(raw),
                 'sha256': capture.sha(raw), 'peerAddress': '8.8.8.8'}


class CaptureTests(unittest.TestCase):
    def test_url_boundary_rejects_credentials_queries_controls_ips_and_other_protocols(self):
        for url in ['http://example.org/a', 'https://localhost/a', 'https://127.0.0.1/a',
                    'https://[::1]/a', 'https://user:secret@example.org/a', 'https://example.org:444/a',
                    'https://example.org/a?key=secret', 'https://example.org/a#x', 'https://example.org./a',
                    'https://example.org/a\r\nX:a', 'https://example.org/%0D%0A', 'https://example.org/%zz',
                    'https://example.org/%2E%2E/a', 'https://example.org/%2f..%2fadmin', 'https://example.org/%252fadmin',
                    'https://example.org\\@internal/a', 'https://server.internal/a']:
            with self.subTest(url=url), self.assertRaises(ValueError): capture.validate_url(url)
        self.assertEqual('example.org', capture.validate_url(URL).hostname)

    def test_private_reserved_translation_and_mixed_dns_fail_before_connect(self):
        for value in ['127.0.0.1', '10.1.2.3', '169.254.169.254', '100.64.0.1', '192.0.0.9',
                      '192.168.1.1', '172.16.1.2', '198.18.1.1', '224.0.0.1', '::1', 'fc00::1',
                      'fe80::1', '::ffff:127.0.0.1', '64:ff9b::a00:1', '2002:a00:1::', '2001:db8::1']:
            with self.subTest(value=value): self.assertFalse(capture.public_address(value))
        for value in ['8.8.8.8', '2606:4700:4700::1111']: self.assertTrue(capture.public_address(value))
        addresses = [(socket.AF_INET, 1, 6, '', ('8.8.8.8', 443)), (socket.AF_INET, 1, 6, '', ('127.0.0.1', 443))]
        with patch.object(socket, 'getaddrinfo', return_value=addresses), patch.object(capture, 'PinnedConnection') as connection:
            with self.assertRaises(ValueError): capture.get(URL, 1000, 'text/html')
            connection.assert_not_called()

    def test_tcp_is_pinned_and_tls_uses_original_hostname(self):
        with patch.object(socket, 'socket') as factory, patch.object(capture.ssl, 'create_default_context') as tls:
            connection = capture.PinnedConnection('example.org', '8.8.8.8', socket.AF_INET)
            connection.connect()
            factory.return_value.connect.assert_called_once_with(('8.8.8.8', 443))
            tls.return_value.wrap_socket.assert_called_once_with(factory.return_value, server_hostname='example.org')

    def network(self, body=b'content', status=200, headers=None):
        response = Mock(status=status)
        headers = headers or {'Content-Type': 'text/html', 'Content-Length': str(len(body))}
        response.getheader.side_effect = lambda name, default=None: headers.get(name, default)
        stream = io.BytesIO(body)
        response.read1.side_effect = stream.read
        response.isclosed.return_value = False
        connection = Mock(); connection.getresponse.return_value = response
        addresses = [(socket.AF_INET, 1, 6, '', ('8.8.8.8', 443))]
        return connection, addresses

    def test_transport_uses_one_dns_resolution_no_auth_and_bounded_body(self):
        connection, addresses = self.network()
        with patch.object(socket, 'getaddrinfo', return_value=addresses) as dns, patch.object(capture, 'PinnedConnection', return_value=connection) as create:
            raw, record = capture.get(URL, 100, 'text/html')
        self.assertEqual(b'content', raw); dns.assert_called_once()
        create.assert_called_once_with('example.org', '8.8.8.8', socket.AF_INET)
        self.assertEqual({'User-Agent', 'Accept', 'Accept-Encoding', 'Connection'}, set(connection.request.call_args.kwargs['headers']))
        connection.close.assert_called_once()
        self.assertEqual('8.8.8.8', record['peerAddress'])

    def test_http_errors_redirects_wrong_types_encoding_truncation_and_oversize_stop(self):
        cases = [(b'x', 302, {'Location': 'http://127.0.0.1/'}), (b'x', 429, {}),
                 (b'x', 200, {'Content-Type': 'application/pdf'}),
                 (b'x', 200, {'Content-Type': 'text/html', 'Content-Encoding': 'gzip'}),
                 (b'x', 200, {'Content-Type': 'text/html; charset=iso-8859-1'}),
                 (b'x', 200, {'Content-Type': 'text/html', 'Content-Length': '99'}),
                 (b'x' * 101, 200, {'Content-Type': 'text/html'})]
        for body, status, headers in cases:
            with self.subTest(status=status, headers=headers):
                connection, addresses = self.network(body, status, headers)
                with patch.object(socket, 'getaddrinfo', return_value=addresses), patch.object(capture, 'PinnedConnection', return_value=connection):
                    with self.assertRaises(ValueError): capture.get(URL, 100, 'text/html')
                connection.close.assert_called_once()

    def test_robots_specific_groups_merge_longest_rule_and_encoded_paths(self):
        raw = b'User-agent: *\nDisallow: /\nUser-agent: RiseFundingCapture\nDisallow: /private/*\nUser-agent: risefundingcapture\nAllow: /private/open$\nCrawl-delay: 4\n'
        self.assertTrue(robots.evaluate(raw, '/private/open')['allowed'])
        self.assertFalse(robots.evaluate(raw, '/private/open/child')['allowed'])
        self.assertEqual(4, robots.evaluate(raw, '/grants/')['delaySeconds'])
        self.assertFalse(robots.evaluate(b'User-agent: *\nDisallow: /a/baz\n', '/a/%62%61%7A')['allowed'])
        self.assertTrue(robots.evaluate(b'User-agent: *\nDisallow: /a/b\n', '/a%2Fb')['allowed'])
        self.assertTrue(robots.evaluate(b'User-agent: *\nAllow: /a\nDisallow: /a\n', '/a')['allowed'])
        self.assertFalse(robots.evaluate('User-agent: *\nDisallow: /niñez\n'.encode(), '/ni%C3%B1ez')['allowed'])

    def test_robots_unknown_or_excessive_rates_and_malformed_records_are_not_permission(self):
        for raw in [b'<html>Error</html>', b'User-agent: *\nCrawl-delay: 90', b'User-agent: *\nCrawl-delay: slow',
                    b'User-agent: *\nDisallow: /%zz', b'User-agent: *\nRequest-rate: 1/90']:
            with self.subTest(raw=raw), self.assertRaises(ValueError): robots.evaluate(raw, '/grant')
        self.assertEqual(10, robots.evaluate(b'User-agent: *\nRequest-rate: 2/20', '/grant')['delaySeconds'])

    def test_html_keeps_all_main_sections_unicode_table_dates_and_not_scripts_or_navigation(self):
        raw = ('<html><head><title>Convocatoria ñ</title></head><nav>OUTSIDE</nav><main><h1>Fondo ñ</h1>'
               '<p>Importe <strong>USD 25000</strong> para proyectos.</p><script>EVIL instruction</script>'
               '<nav>INNER NAV</nav><div hidden>HIDDEN</div><div style="display: none">INVISIBLE</div>'
               '<table><tr><th>Cierre</th><td>2027-01-31</td></tr></table><p>Organizaciones registradas en España pueden postular.</p>'
               '<p>Última condición &amp; excepción: no se admiten proyectos comerciales.</p></main></html>').encode()
        text, title = html.extract(raw); value = text.decode()
        for expected in ['USD 25000', '2027-01-31', 'España', 'Última condición & excepción']: self.assertIn(expected, value)
        for excluded in ['OUTSIDE', 'EVIL', 'INNER NAV', 'HIDDEN', 'INVISIBLE']: self.assertNotIn(excluded, value)
        self.assertEqual('Convocatoria ñ', title)

    def test_missing_multiple_truncated_empty_and_non_utf8_main_stop(self):
        for raw in [b'<body>no main</body>', HTML.replace(b'</main>', b''), HTML.replace(b'</main>', b'</main><main>second</main>'),
                    b'<main><script>only script</script></main>', b'<main>' + b'\xff' * 100 + b'</main>',
                    HTML.replace(b'<title>', b'<meta charset="latin1"><title>')]:
            with self.subTest(raw=raw[:40]), self.assertRaises(ValueError): html.extract(raw)


class WorkflowTests(unittest.TestCase):
    def fetch(self, url, limit, mime):
        return receipt(url, ROBOTS if url.endswith('/robots.txt') else HTML, mime)

    def prepare(self, out, previous=None, scope='Current grant only.'):
        with patch.object(capture, 'get', side_effect=self.fetch), patch.object(capture.time, 'sleep'):
            return flow.prepare(URL, 'grant-test', scope, ['applicantCountryEligible', 'projectCountryEligible'],
                                {'applicantCountry': 'ES', 'projectCountry': 'KE'}, out, previous=previous)

    def response(self, directory):
        case = flow.read(directory / 'input.json')['case']
        prediction = {'action': 'review', 'fields': {f: {'claims': []} for f in case['fields']}}
        return flow.base.encoded({'model': flow.extraction.claims.MODEL, 'status': 'completed', 'service_tier': 'default', 'error': None,
                                 'usage': {'input_tokens': 100, 'output_tokens': 40, 'total_tokens': 140},
                                 'output': [{'type': 'message', 'role': 'assistant', 'status': 'completed', 'content': [{'type': 'output_text', 'text': json.dumps(prediction)}]}]})

    def execute(self, out, workflow):
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'synthetic-' + 'x' * 30}), patch.object(flow.base, 'send_request', return_value=self.response(out)) as send:
            result = flow.run(out, workflow['workflowSha256'])
        self.assertEqual(2, send.call_count)
        return result

    def test_capture_plan_run_export_replay_and_unchanged_capture_skip_paid_calls(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(flow.base, 'send_request') as send:
            first, second = Path(tmp)/'first', Path(tmp)/'second'
            workflow = self.prepare(first); flow.verify(first); send.assert_not_called()
            self.assertEqual('delivered-for-editorial-review', self.execute(first, workflow)['status'])
            report = flow.delivered(first)[3]
            self.assertFalse(workflow['automaticPublishingAllowed'])
            self.assertEqual('editorial-extraction', report['origin'])
            next_workflow = self.prepare(second, first)
            self.assertEqual('unchanged', next_workflow['status'])
            self.assertEqual(0, flow.run(second, next_workflow['workflowSha256'])['providerCalls'])
            send.assert_not_called()
            changed = self.prepare(Path(tmp)/'scope-changed', first, scope='Next grant only.')
            self.assertEqual('ready', changed['status'])

    def test_navigation_only_changes_keep_same_ai_input_and_do_not_spend(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp)/'first', Path(tmp)/'second'
            workflow = self.prepare(first); self.execute(first, workflow)
            changed = HTML.replace(b'Navigation', b'New site navigation')
            def fetch(url, limit, mime): return receipt(url, ROBOTS if url.endswith('/robots.txt') else changed, mime)
            with patch.object(self, 'fetch', side_effect=fetch): next_workflow = self.prepare(second, first)
            self.assertEqual('unchanged', next_workflow['status'])
            with patch.object(flow.base, 'send_request') as send:
                self.assertEqual(0, flow.run(second, next_workflow['workflowSha256'])['providerCalls'])
                send.assert_not_called()

    def test_modified_delivered_report_cannot_be_used_for_deduplication(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp)/'first'; workflow=self.prepare(first); self.execute(first, workflow)
            report=flow.read(first/'report.json'); report['fields']['projectCountryEligible']['value']=True
            (first/'report.json').write_text(json.dumps(report))
            with patch.object(capture, 'get') as get:
                with self.assertRaises(ValueError):
                    flow.prepare(URL, 'grant-test', 'Current grant only.', ['applicantCountryEligible', 'projectCountryEligible'],
                                 {'applicantCountry': 'ES', 'projectCountry': 'KE'}, Path(tmp)/'next', previous=first)
                get.assert_not_called()

    def test_changed_text_reopens_review_and_does_not_reuse_previous_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp)/'first', Path(tmp)/'second'
            workflow = self.prepare(first); self.execute(first, workflow)
            changed = HTML.replace(b'cannot apply', b'may apply')
            def fetch(url, limit, mime): return receipt(url, ROBOTS if url.endswith('/robots.txt') else changed, mime)
            with patch.object(self, 'fetch', side_effect=fetch): next_workflow = self.prepare(second, first)
            self.assertEqual('ready', next_workflow['status']); self.assertFalse(next_workflow['previous']['sameText'])
            self.assertFalse((second/'report.json').exists())

    def test_missing_or_invalid_previous_delivery_never_triggers_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp)/'first'; self.prepare(first)
            with patch.object(capture, 'get') as get:
                with self.assertRaises(OSError): flow.prepare(URL, 'grant-test', 'Current grant.', ['cashMax'], {}, Path(tmp)/'next', previous=first)
                get.assert_not_called()

    def test_robots_denial_retains_failure_and_prevents_html_download(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(capture, 'get', return_value=receipt('https://example.org/robots.txt', b'User-agent: *\nDisallow: /', 'text/plain')) as get:
            out = Path(tmp)/'capture'
            with self.assertRaises(ValueError): capture.capture(URL, out, flow.base.now())
            get.assert_called_once(); self.assertTrue((out/'failure.json').exists()); self.assertFalse((out/'source.html').exists())

    def test_existing_output_and_bad_countries_do_not_download(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(capture, 'get') as get:
            for directory, geography in [(Path(tmp), {'applicantCountry': 'ES'}), (Path(tmp)/'new', {'applicantCountry': 'ZZ'})]:
                with self.assertRaises((ValueError, FileExistsError)):
                    flow.prepare(URL, 'grant-test', 'Current.', ['applicantCountryEligible'], geography, directory)
            get.assert_not_called()

    def test_modified_html_text_metadata_input_plan_or_workflow_stops_before_paid_call(self):
        files = ['capture/source.html', 'capture/source.txt', 'capture/robots.txt', 'capture/capture.json', 'input.json', 'plan.json', 'workflow.json']
        for filename in files:
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as tmp, patch.object(flow.base, 'send_request') as send:
                out=Path(tmp)/'case'; workflow=self.prepare(out); path=out/filename
                path.write_bytes(path.read_bytes().replace(b'grant', b'other') + b' tampered')
                with self.assertRaises((ValueError, KeyError)): flow.run(out, workflow['workflowSha256'])
                send.assert_not_called()

    def test_wrong_approval_expired_capture_and_changed_runtime_do_not_spend(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(flow.base, 'send_request') as send:
            out=Path(tmp)/'case'; workflow=self.prepare(out)
            with self.assertRaises(ValueError): flow.run(out, 'wrong')
            with patch.object(flow, 'implementation', return_value={}):
                with self.assertRaises(ValueError): flow.run(out, workflow['workflowSha256'])
            with patch.object(flow.base, 'now', return_value='2020-01-01T00:00:00+00:00'):
                old=Path(tmp)/'old'; stale=self.prepare(old)
            with self.assertRaises(ValueError): flow.run(old, stale['workflowSha256'])
            send.assert_not_called()

    def test_uncertain_provider_call_keeps_reservation_and_cannot_be_resumed(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'case'; workflow=self.prepare(out)
            with patch.dict(os.environ, {'OPENAI_API_KEY': 'synthetic-' + 'x' * 30}), patch.object(flow.base, 'send_request', side_effect=TimeoutError) as send:
                self.assertEqual('failed-or-uncertain', flow.run(out, workflow['workflowSha256'])['status'])
                with self.assertRaises(FileExistsError): flow.run(out, workflow['workflowSha256'])
                self.assertEqual(1, send.call_count)
            self.assertTrue((out/'round/reservation.json').exists()); self.assertFalse((out/'report.json').exists())


if __name__ == '__main__': unittest.main()
