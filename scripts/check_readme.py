"""Validate the Trilha README, its local artwork, and its public release links."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
REPO = '/NullSpecterK/trilha-de-ciberseguranca'
RELEASE = REPO + '/releases/download/'
COVER = 'assets/trilha-capa.svg'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def source_links(text):
    require(len(re.findall(r'^# ', text, re.M)) == 1, 'Expected one top-level heading')
    require('cybersecurity-learning-path' not in text, 'Private repo must not be linked')
    require(not re.search(r'(?i)<(?!/?(?:details|summary)>)[a-z/!]', text),
            'Unexpected HTML in README')
    links = list(dict.fromkeys(re.findall(r'\]\(([^)]+)\)', text)))
    require(COVER in links, 'Cover reference missing')
    require(not re.search(r'(?i)(?:javascript|data|file|vbscript)\s*:', text),
            'Unsafe link scheme')
    require(all(len(u) <= 300 and not re.search(r'[\s\\]', u) for u in links),
            'Invalid URL')
    downloads = 0
    for href in links:
        if href == COVER:
            continue
        u = urlsplit(href)
        require(u.scheme == 'https' and u.netloc in {
            'github.com', 'raw.githubusercontent.com', 'kaikysec.vercel.app'
        } and not u.query, 'Unapproved URL: ' + href)
        if u.netloc == 'github.com':
            require(u.path == '/NullSpecterK' or u.path.startswith(REPO + '/'),
                    'GitHub URL does not target the public project: ' + href)
            if u.path.startswith(RELEASE):
                require(re.fullmatch(RELEASE + r'[a-z0-9.-]+/KaikySec-Trilha-[a-zA-Z0-9.-]+\.(exe|deb|apk)',
                                     u.path), 'Invalid installer path')
                downloads += 1
        elif u.netloc == 'kaikysec.vercel.app':
            require(u.path == '/trilha.html' and u.fragment in {
                'comece-aqui', 'instalar-app'
            }, 'Unexpected route into the Trilha')
        else:
            require(u.path == '/NullSpecterK/NullSpecterK/main/assets/kaikysec-desktop-mobile.webp',
                    'Unexpected screenshot URL')
    require(downloads >= 5, 'One or more installer links are missing')
    return [u for u in links if u != COVER]


def validate_cover(data):
    require(len(data) <= 100_000 and not re.search(br'<!\s*(?:DOCTYPE|ENTITY)', data, re.I),
            'SVG must be a small static file with no DTD')
    root = ElementTree.fromstring(data)
    ns = '{http://www.w3.org/2000/svg}'
    require(root.tag == ns + 'svg' and root.get('viewBox'), 'Cover requires a responsive SVG viewBox')
    require(root.find(ns + 'title') is not None, 'Cover requires an accessible title')
    tags = {'svg', 'title', 'desc', 'defs', 'linearGradient', 'stop', 'pattern',
            'path', 'rect', 'g', 'circle', 'text'}
    for node in root.iter():
        require(node.tag.startswith(ns) and node.tag[len(ns):] in tags,
                'Unsupported SVG element: ' + node.tag)
        for key, value in node.attrib.items():
            local = key.rsplit('}', 1)[-1].lower()
            require(not local.startswith('on') and local not in {'href', 'src', 'style'},
                    'Active SVG attribute: ' + key)
            if re.search(r'(?i)url\s*\(', value):
                require(re.fullmatch(r'url\(#[\w-]+\)', value) is not None,
                        'SVG can only reference an internal paint resource')


def check_link(href):
    download = urlsplit(href).path.startswith(RELEASE)
    args = ['curl', '--silent', '--show-error', '--location', '--max-redirs', '5',
            '--proto', '=https', '--proto-redir', '=https', '--retry', '1',
            '--max-time', '16', '--output', '/dev/null', '--write-out', '%{http_code} %{url_effective}']
    if download:
        args.extend(['--range', '0-0', '--max-filesize', '1048576'])
    code, final = subprocess.check_output([*args, href], text=True, timeout=40).split(maxsplit=1)
    expected = '206' if download else '200'
    require(code == expected, f'Expected HTTP {expected}, got {code}: {href}')
    require(urlsplit(final).hostname in {'github.com', 'raw.githubusercontent.com',
                                          'kaikysec.vercel.app', 'release-assets.githubusercontent.com',
                                          'objects.githubusercontent.com'},
            'Unexpected redirect: ' + href)
    print(code, href, flush=True)


def main():
    links = source_links((ROOT / 'README.md').read_text(encoding='utf-8'))
    validate_cover((ROOT / COVER).read_bytes())
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(check_link, links))
    print(f'PASS: static SVG and {len(links)} public links')


if __name__ == '__main__':
    main()
