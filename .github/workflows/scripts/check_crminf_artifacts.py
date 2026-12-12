"""Verify exact saved delivery archives; never rebuild catalog content."""
import hashlib
import json
from pathlib import Path
import sys
import tarfile
import time
import urllib.request

EXPECTED = {
    'candidate': ('cab3506ba1d70ed824402891fbd183b85e1f1556702d873666ac74fb3e47160f', '20261211T164837Z-1725dda735a6'),
    'baseline': ('7330de42bda41c11e3f111a24a9ab8c5ce597cf37577acd753a11bede60bda73', '20261211T123413Z-06f14e6474bc'),
}
LINKS = ['https://www.wikidata.org/wiki/Q142435452', 'https://cidoc-crm.org/crminf',
         'https://gitlab.isl.ics.forth.gr/cidoc-crm/compatible-models/crminf',
         'https://cidoc-crm.org/crminf/ModelVersion/crminf-1.2.1']

def check_page(body):
    for link in LINKS:
        assert link in body, f'CRMinf page missing {link}'

def main():
    if sys.argv[1] == '--live':
        request = urllib.request.Request('https://openknowledgegraphs.com/resource/crminf/?check=' + str(time.time_ns()), headers={'Cache-Control':'no-cache','User-Agent':'OKG-recovery-verifier'})
        with urllib.request.urlopen(request, timeout=30) as r:
            assert r.status == 200
            check_page(r.read().decode())
        print('CRMinf live page and four identity/access links verified')
        return
    root = Path(sys.argv[1])
    for name, (digest, generation) in EXPECTED.items():
        archive = root / name / 'artifact.tar'
        assert hashlib.sha256(archive.read_bytes()).hexdigest() == digest, f'{name} archive checksum mismatch'
        dest = root / name / 'files'
        dest.mkdir()
        with tarfile.open(archive) as tar:
            tar.extractall(dest, filter='data')
        manifest = json.loads((dest / 'data/manifest.json').read_text())
        assert manifest['generationId'] == generation
        if name == 'candidate':
            check_page((dest / 'resource/crminf/index.html').read_text())
        print(f'{name}: exact archive and generation verified')

if __name__ == '__main__':
    main()
