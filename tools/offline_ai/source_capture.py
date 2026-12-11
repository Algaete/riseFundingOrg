"""Capture exactly one public HTTPS HTML page after checking its robots policy."""
import hashlib
import http.client
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import time
from urllib.parse import urlsplit

import source_html
import source_robots

VERSION = 'public-html-capture-2026-12-11-v1'
TIMEOUT = 20
CODE_FILES = ('source_capture.py', 'source_html.py', 'source_robots.py')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fingerprint():
    return {name: sha((Path(__file__).parent / name).read_bytes()) for name in CODE_FILES}


def validate_url(url):
    if not isinstance(url, str) or not 1 <= len(url) <= 2000 or any(ord(c) <= 32 or ord(c) >= 127 for c in url) or '\\' in url:
        raise ValueError('invalid-source-url')
    parsed = urlsplit(url)
    host = parsed.hostname or ''
    labels = host.split('.')
    if (parsed.scheme != 'https' or parsed.netloc != host or parsed.query or parsed.fragment
            or '?' in url or '#' in url or len(host) > 253 or len(labels) < 2
            or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label) for label in labels)
            or host.endswith(('.local', '.localhost', '.internal', '.test', '.invalid'))):
        raise ValueError('only-canonical-public-https-url')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError('ip-literal-not-allowed')
    source_robots.octets(parsed.path)
    if (not parsed.path.startswith('/') or re.search(r'%(?:2f|5c|3f|23|25)', parsed.path, re.I)
            or any(part in ('.', '..') for part in source_robots.octets(parsed.path).split('/'))):
        raise ValueError('noncanonical-source-path')
    return parsed


def public_address(value):
    address = ipaddress.ip_address(value)
    if not address.is_global or address.is_multicast or address.is_reserved:
        return False
    if address.version == 4:
        return not any(address in ipaddress.ip_network(n) for n in ('192.0.0.0/24', '192.88.99.0/24', '198.18.0.0/15'))
    return (address in ipaddress.ip_network('2000::/3') and
            not any(address in ipaddress.ip_network(n) for n in ('2001::/23', '2001:db8::/32', '2002::/16', '3fff::/20')))


class PinnedConnection(http.client.HTTPSConnection):
    def __init__(self, host, address, family):
        super().__init__(host, 443, timeout=TIMEOUT, context=ssl.create_default_context())
        self.address, self.family = address, family

    def connect(self):
        raw = socket.socket(self.family, socket.SOCK_STREAM)
        try:
            raw.settimeout(self.timeout)
            raw.connect((self.address, 443))
            # TLS still verifies the original DNS hostname; the TCP peer is pinned.
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def get(url, limit, mime):
    parsed = validate_url(url)
    addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not public_address(row[4][0]) for row in addresses):
        raise ValueError('source-resolved-to-blocked-network')
    # Select one validated address. No redirects, proxies, cookies, retries or second resolution.
    row = sorted(addresses, key=lambda r: r[0] != socket.AF_INET)[0]
    connection = PinnedConnection(parsed.hostname, row[4][0], row[0])
    deadline = time.monotonic() + TIMEOUT
    try:
        connection.request('GET', parsed.path, headers={'User-Agent': source_robots.USER_AGENT,
                           'Accept': mime, 'Accept-Encoding': 'identity', 'Connection': 'close'})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError('source-http-status-' + str(response.status))
        content_type = response.getheader('Content-Type', '')
        if content_type.split(';', 1)[0].strip().lower() != mime:
            raise ValueError('unsupported-content-type')
        charset = re.search(r'charset\s*=\s*[\"\']?([^;\s\"\']+)', content_type, re.I)
        if charset and charset[1].lower().replace('-', '') not in ('utf8', 'usascii'):
            raise ValueError('unsupported-http-encoding')
        if response.getheader('Content-Encoding', 'identity').lower() != 'identity':
            raise ValueError('compressed-response-not-requested')
        length = response.getheader('Content-Length')
        if length is not None and (not length.isdigit() or int(length) > limit):
            raise ValueError('response-size-limit')
        data = bytearray()
        while True:
            if response.isclosed():
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError('response-time-limit')
            # read1 returns available bytes; a slow stream cannot reset the total deadline.
            response.fp.raw._sock.settimeout(remaining)
            chunk = response.read1(min(65536, limit + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > limit:
                raise ValueError('response-size-limit')
        if length is not None and len(data) != int(length):
            raise ValueError('truncated-response')
        return bytes(data), {'url': url, 'status': 200, 'contentType': content_type,
                             'bytes': len(data), 'sha256': sha(data), 'peerAddress': row[4][0]}
    finally:
        connection.close()


def save(path, value):
    with path.open('x', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2); handle.write('\n')


def capture(url, directory, now):
    parsed = validate_url(url)
    directory.mkdir(parents=True, exist_ok=False)
    save(directory / 'attempt.json', {'url': url, 'startedAtUtc': now, 'version': VERSION})
    try:
        robots_url = 'https://' + parsed.hostname + '/robots.txt'
        robots, robot_receipt = get(robots_url, source_robots.MAX_BYTES, 'text/plain')
        (directory / 'robots.txt').write_bytes(robots)
        rule = source_robots.evaluate(robots, parsed.path)
        if not rule['allowed']:
            raise ValueError('robots-disallowed')
        time.sleep(rule['delaySeconds'])
        raw, receipt = get(url, source_html.MAX_HTML, 'text/html')
        (directory / 'source.html').write_bytes(raw)
        text, title = source_html.extract(raw)
        (directory / 'source.txt').write_bytes(text)
        metadata = {'version': VERSION, 'sourceUrl': url, 'capturedAtUtc': now,
                    'userAgent': source_robots.USER_AGENT, 'normalization': source_html.VERSION,
                    'implementationSha256': fingerprint(), 'html': receipt, 'robots': robot_receipt,
                    'robotsDecision': rule, 'textSha256': sha(text), 'textBytes': len(text), 'title': title,
                    'scope': 'one-static-main-region-no-linked-resources', 'automaticRetries': 0}
        save(directory / 'capture.json', metadata)
        return metadata
    except (ValueError, OSError, http.client.HTTPException) as exc:
        save(directory / 'failure.json', {'status': 'stopped', 'errorType': type(exc).__name__,
                                         'reason': str(exc) if isinstance(exc, ValueError) else 'network-failure', 'automaticRetries': 0})
        raise


def verify(directory):
    # Independently regenerate normalized text from the preserved HTML, offline.
    if (directory / 'capture.json').stat().st_size > 32_000 or (directory / 'source.txt').stat().st_size > source_html.MAX_TEXT:
        raise ValueError('capture-metadata-or-text-size-limit')
    metadata = json.loads((directory / 'capture.json').read_text())
    parsed = validate_url(metadata['sourceUrl'])
    if metadata['version'] != VERSION or metadata['implementationSha256'] != fingerprint() or metadata['normalization'] != source_html.VERSION:
        raise ValueError('capture-implementation-changed')
    for name, key, maximum in [('source.html', 'html', source_html.MAX_HTML), ('robots.txt', 'robots', source_robots.MAX_BYTES)]:
        path = directory / name
        if path.stat().st_size > maximum or sha(path.read_bytes()) != metadata[key]['sha256'] or path.stat().st_size != metadata[key]['bytes']:
            raise ValueError('capture-bytes-changed')
    if metadata['html']['url'] != metadata['sourceUrl'] or metadata['robots']['url'] != 'https://' + parsed.hostname + '/robots.txt':
        raise ValueError('capture-url-changed')
    decision = source_robots.evaluate((directory / 'robots.txt').read_bytes(), parsed.path)
    if not decision['allowed'] or decision != metadata['robotsDecision']:
        raise ValueError('capture-robots-changed')
    text, title = source_html.extract((directory / 'source.html').read_bytes())
    if (text != (directory / 'source.txt').read_bytes() or sha(text) != metadata['textSha256']
            or len(text) != metadata['textBytes'] or title != metadata['title']):
        raise ValueError('capture-text-changed')
    return metadata, text
