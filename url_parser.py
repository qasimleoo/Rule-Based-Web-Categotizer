"""URL parser - extracts structured features from any URL."""

import re
from urllib.parse import urlparse, parse_qs
from dataclasses import dataclass, field
from typing import List
from word_splitter import WordSplitter


@dataclass
class URLFeatures:
    original_url: str
    scheme: str = ""
    domain: str = ""
    subdomain: str = ""
    sld: str = ""
    tld: str = ""
    path: str = ""
    path_tokens: List[str] = field(default_factory=list)
    query_params: dict = field(default_factory=dict)
    split_tokens: List[str] = field(default_factory=list)
    all_tokens: List[str] = field(default_factory=list)
    url_length: int = 0
    path_depth: int = 0
    is_ip: bool = False


COMPOUND_TLDS = {
    'co.uk','co.in','co.jp','com.au','com.br','org.uk',
    'net.au','ac.uk','gov.uk','edu.au','co.nz','co.za',
    'com.mx','com.sg','co.kr','com.cn','com.tw','co.id',
}

_splitter = WordSplitter()


def parse_url(raw: str) -> URLFeatures:
    raw = raw.strip()
    url = raw if re.match(r'^https?://', raw) else f'http://{raw}'
    parsed = urlparse(url)

    f = URLFeatures(original_url=raw)
    f.scheme = parsed.scheme
    f.domain = parsed.netloc.lower().split(':')[0]
    f.path = parsed.path
    f.query_params = parse_qs(parsed.query)
    f.url_length = len(url)

    # Domain parts
    domain = f.domain
    if domain.startswith('www.'):
        domain = domain[4:]
    parts = domain.split('.')
    if len(parts) >= 3 and '.'.join(parts[-2:]) in COMPOUND_TLDS:
        f.tld = '.'.join(parts[-2:])
        f.sld = parts[-3]
        f.subdomain = '.'.join(parts[:-3])
    elif len(parts) >= 2:
        f.tld = parts[-1]
        f.sld = parts[-2]
        f.subdomain = '.'.join(parts[:-2])
    else:
        f.sld = parts[0]

    # Path tokens
    f.path_tokens = [t for t in f.path.strip('/').split('/') if t]
    f.path_depth = len(f.path_tokens)

    # Compound word splitting
    sld_words = _splitter.split_domain(f.sld) if f.sld else []
    path_words = []
    for t in f.path_tokens:
        for st in re.split(r'[\-_]', t):
            if st and not st.isdigit():
                path_words.extend(_splitter.split(st))
    sub_words = _splitter.split_domain(f.subdomain) if f.subdomain else []

    f.split_tokens = list(set(
        w.lower() for w in sld_words + path_words + sub_words if w and len(w) > 1
    ))

    basic = re.split(r'[/.\-_?&=+%]+', f'{f.domain} {f.path}')
    basic = [t.lower() for t in basic if t]
    f.all_tokens = list(set(basic + f.split_tokens))

    f.is_ip = bool(re.match(r'^\d{1,3}(\.\d{1,3}){3}$', f.domain))
    return f