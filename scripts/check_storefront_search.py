"""Black-box acceptance for a local storefront built from the pinned checkout."""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / '.cache/m10/online-boutique'
BASE = 'c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712'


class ProductLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.search_fields = []
        self.form_action = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'form':
            if attrs.get('method', 'get').lower() == 'get':
                self.form_action = attrs.get('action', '')
        elif tag == 'input' and self.form_action is not None and attrs.get('name') == 'q':
            self.search_fields.append((self.form_action, attrs.get('value', '')))
        elif tag == 'a':
            href = attrs.get('href', '')
            if '/product/' in href:
                self.ids.append(href.rsplit('/product/', 1)[1])

    def handle_endtag(self, tag):
        if tag == 'form':
            self.form_action = None


def cases():
    blob = subprocess.check_output(['git', '-C', str(REPO), 'show',
                                    BASE + ':src/productcatalogservice/products.json'])
    products = json.loads(blob)['products']
    for query in ('', '   ', 'SunGlas', 'AVIATOR', '  ACCESSORIES  ', 'accessor',
                  'clothing', 'definitely-absent', '<script>alert(137)</script>',
                  '  "tea" & <coffee>  ', 'a+b%20c', '  चहा  ', 'SUNGLAS'):
        term = query.strip().lower()
        ids = [p['id'] for p in products if term in p['name'].lower()
               or term in p['description'].lower() or term in [c.lower() for c in p['categories']]]
        yield query, ids


def acceptance_cases():
    # Fixed expectations from the pinned catalog, independent of cases().
    rows = [
        ('\tKiTcHeN  ', ['LS4PSXUNUM', '9SIQT8TOJO', '6E92ZMYYFZ']),
        ('kitche', ['LS4PSXUNUM', '9SIQT8TOJO']),
        ('outfits', ['OLJCESPC7Z', '1YMWWN1N4O']),
        ('Salt & Pepper', ['LS4PSXUNUM']),
        ('TOPS', ['66VCHSJNUP']),
        ('footwe', []),
        ('57 oz (1.7 l)', ['9SIQT8TOJO']),
        ("'\"<strong>example</strong>", []),
        ('\u00a0\u00a0', 'OLJCESPC7Z 66VCHSJNUP 1YMWWN1N4O L9ECAV7KIM 2ZYFJ3GM2N 0PUK6V6EV0 LS4PSXUNUM 9SIQT8TOJO 6E92ZMYYFZ'.split()),
    ]
    yield from rows
    yield from reversed(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:8080/')
    parser.add_argument('--list-cases', action='store_true')
    args = parser.parse_args()
    if urlsplit(args.base_url).hostname not in {'localhost', '127.0.0.1', '::1'}:
        parser.error('Use a local test deployment')
    for query, expected in (*cases(), *acceptance_cases()):
        if args.list_cases:
            print(repr(query), expected)
            continue
        start = time.monotonic()
        with urlopen(args.base_url.rstrip('/') + '/?' + urlencode({'q': query}), timeout=2) as response:
            html = response.read().decode()
            assert response.status == 200
        elapsed = time.monotonic() - start
        links = ProductLinks()
        links.feed(html)
        expected_action = urlsplit(args.base_url).path.rstrip('/') + '/'
        assert (expected_action, query.strip()) in links.search_fields, (query, links.search_fields)
        assert links.ids == expected, (query, expected, links.ids)
        heading = 'Search results' if query.strip() else 'Hot Products'
        assert f'<h3>{heading}</h3>' in html, query
        assert ('<p>No matching products.</p>' in html) == (not expected), query
        assert '<strong>example</strong>' not in html
        assert '<script>alert(137)</script>' not in html and elapsed <= 2
        print(repr(query), len(expected), f'{elapsed:.3f}s')


if __name__ == '__main__':
    main()
