"""Extract one explicit main region from static UTF-8 HTML, preserving all its text."""
from html.parser import HTMLParser
import re

VERSION = 'static-main-text-2026-12-11-v1'
MAX_HTML = 2_000_000
MAX_TEXT = 600_000
VOID = set('area base br col embed hr img input link meta param source track wbr'.split())
EXCLUDE = set('script style template noscript svg nav form'.split())
BLOCK = set('main article section aside header footer div p h1 h2 h3 h4 h5 h6 ul ol li dl dt dd table tr td th caption blockquote pre br hr'.split())


class MainParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.parts, self.titles = [], [], []
        self.regions = self.closed = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta':
            charset = attrs.get('charset')
            if charset and charset.lower().replace('-', '') != 'utf8':
                raise ValueError('unsupported-html-encoding')
        main = tag == 'main' or (attrs.get('role') or '').lower() == 'main'
        if main:
            self.regions += 1
            if self.regions > 1:
                raise ValueError('multiple-main-regions')
        style = re.sub(r'\s+', '', attrs.get('style') or '').lower()
        hidden = (tag in EXCLUDE or 'hidden' in attrs or (attrs.get('aria-hidden') or '').lower() == 'true'
                  or 'display:none' in style or 'visibility:hidden' in style)
        parent_main = any(row[1] for row in self.stack)
        suppressed = hidden or any(row[2] for row in self.stack)
        if (main or parent_main) and not suppressed and tag in BLOCK:
            self.parts.append('\n')
        if tag not in VOID:
            self.stack.append((tag, main, suppressed))
            if len(self.stack) > 256:
                raise ValueError('html-too-deep')

    def handle_endtag(self, tag):
        indices = [i for i, row in enumerate(self.stack) if row[0] == tag]
        if not indices:
            return
        index = indices[-1]
        closing = self.stack[index:]
        if any(row[1] for row in closing):
            if not self.stack[index][1]:
                raise ValueError('unclosed-main-region')
            self.closed += 1
        if any(row[1] for row in self.stack) and not any(row[2] for row in self.stack) and tag in BLOCK:
            self.parts.append('\n')
        del self.stack[index:]

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if any(row[0] == 'title' for row in self.stack):
            self.titles.append(data)
        if any(row[1] for row in self.stack) and not any(row[2] for row in self.stack):
            self.parts.append(data)


def extract(raw):
    if not 1 <= len(raw) <= MAX_HTML:
        raise ValueError('html-size-limit')
    html = raw.decode('utf-8-sig', errors='strict')
    if '\x00' in html:
        raise ValueError('nul-in-html')
    parser = MainParser(); parser.feed(html); parser.close()
    if parser.regions != 1 or parser.closed != 1:
        raise ValueError('one-complete-main-required')
    lines = [re.sub(r'\s+', ' ', line).strip() for line in ''.join(parser.parts).splitlines()]
    text = ('\n'.join(line for line in lines if line) + '\n').encode('utf-8')
    if not 80 <= len(text) <= MAX_TEXT:
        raise ValueError('main-text-size-limit')
    title = re.sub(r'\s+', ' ', ''.join(parser.titles)).strip()[:300]
    return text, title
