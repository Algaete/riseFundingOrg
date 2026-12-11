"""Bounded robots rules for one operator-selected HTML page; no crawler queue."""
import re
from urllib.parse import unquote_to_bytes

PRODUCT = 'RiseFundingCapture'
USER_AGENT = PRODUCT + '/1.0 (operator-requested grant source capture)'
MAX_BYTES = 131_072
UNRESERVED = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~')


def octets(value):
    result, index = [], 0
    while index < len(value):
        char = value[index]
        if char == '%':
            pair = value[index + 1:index + 3]
            if len(pair) != 2 or not re.fullmatch('[0-9a-fA-F]{2}', pair):
                raise ValueError('invalid-percent-encoding')
            byte = int(pair, 16)
            if byte < 32 or byte == 127:
                raise ValueError('control-in-path')
            result.append(chr(byte) if chr(byte) in UNRESERVED else '%' + pair.upper())
            index += 3
        else:
            if ord(char) < 32 or ord(char) == 127:
                raise ValueError('control-in-path')
            result.append(char if ord(char) < 128 else ''.join('%%%02X' % b for b in char.encode()))
            index += 1
    return ''.join(result)


def matches(pattern, path):
    # Greedy glob matching, without a backtracking regular expression from the site.
    pattern = octets(pattern)
    anchored = pattern.endswith('$')
    pattern = pattern[:-1] if anchored else pattern + '*'
    i = j = 0
    star = -1
    retry = 0
    while j < len(path):
        if i < len(pattern) and pattern[i] == '*':
            star, retry = i, j
            i += 1
        elif i < len(pattern) and pattern[i] == path[j]:
            i += 1; j += 1
        elif star >= 0:
            retry += 1; j = retry; i = star + 1
        else:
            return False
    return all(c == '*' for c in pattern[i:])


def evaluate(raw, path):
    if len(raw) > MAX_BYTES:
        raise ValueError('robots-too-large')
    text = raw.decode('utf-8-sig', errors='strict')
    groups, current = [], None
    for original in text.splitlines():
        line = original.split('#', 1)[0].strip()
        if not line:
            continue
        if ':' not in line or len(line) > 2048:
            raise ValueError('unsupported-robots-record')
        key, value = (p.strip() for p in line.split(':', 1))
        key = key.lower()
        if key == 'user-agent':
            if not re.fullmatch(r'[A-Za-z_\-0-9]+|\*', value):
                raise ValueError('unsupported-robots-agent')
            if current is None or current['records']:
                current = {'agents': [], 'records': []}; groups.append(current)
            current['agents'].append(value.lower())
        elif key in ('allow', 'disallow', 'crawl-delay', 'request-rate'):
            if current is None:
                raise ValueError('ungrouped-robots-rule')
            current['records'].append((key, value))
        # Other records (e.g. Sitemap) neither grant access nor end a group.
    if sum(len(g['records']) for g in groups) > 512:
        raise ValueError('too-many-robots-rules')
    specific = [g for g in groups if PRODUCT.lower() in g['agents']]
    selected = specific or [g for g in groups if '*' in g['agents']]
    rules, delay = [], 2.0
    path = octets(path)
    for group in selected:
        for key, value in group['records']:
            if key in ('allow', 'disallow'):
                if not value:
                    continue
                if not value.startswith('/') or len(value) > 1024 or value.count('*') > 16 or '$' in value[:-1]:
                    raise ValueError('unsupported-robots-pattern')
                if matches(value, path):
                    specificity = len(unquote_to_bytes(value.replace('*', '').rstrip('$')))
                    rules.append((specificity, key == 'allow'))
            else:
                if key == 'crawl-delay' and re.fullmatch(r'\d+(?:\.\d+)?', value):
                    requested = float(value)
                elif key == 'request-rate' and re.fullmatch(r'[1-9]\d*/[1-9]\d*', value):
                    count, seconds = map(int, value.split('/')); requested = seconds / count
                else:
                    raise ValueError('unsupported-robots-rate')
                if not 0 <= requested <= 60:
                    raise ValueError('robots-delay-requires-scheduling')
                delay = max(delay, requested)
    return {'allowed': max(rules, default=(0, True))[1], 'delaySeconds': delay}
