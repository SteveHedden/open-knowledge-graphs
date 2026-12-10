#!/usr/bin/env python3
"""Publish editorial homepage assets over a verified catalog, never main's data."""
from __future__ import annotations
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import catalog_snapshot as catalog
from publication_privacy import is_private_path

ASSETS = ('index.html', 'app.js', 'style.css', 'featured.json', 'contribute.js')
OPTIONAL_ASSETS = ('about.html', 'og-image.png')

def assets(source):
    return ASSETS + tuple(n for n in OPTIONAL_ASSETS if (source / 'site' / n).exists())

BADGES = {'release', 'metadata', 'popular'}
SCOPED_FILES = {'site/' + p for p in ASSETS + OPTIONAL_ASSETS} | {
    'scripts/homepage_release.py', 'tests/test_homepage_release.py',
    'tests/catalog_browser.test.js', 'docs/homepage-publishing.md',
    '.github/workflows/publish-homepage.yml', '.github/workflows/validate.yml',
}


def rollback_baseline(repository):
    """Pin the latest verified homepage only when it belongs to the live data."""
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=repository)

    baseline = git('rev-parse', 'catalog-current^{commit}').decode().strip()
    exists = subprocess.run(['git', 'rev-parse', '--verify', '--quiet',
                             'refs/tags/homepage-current^{commit}'],
                            cwd=repository, capture_output=True)
    if exists.returncode:
        return baseline
    homepage = exists.stdout.decode().strip()
    for name in ('data/manifest.json', 'data/jobs/manifest.json'):
        if git('show', f'{baseline}:{name}') != git('show', f'{homepage}:{name}'):
            return baseline
    return homepage


def validate_selection(source, baseline):
    config = json.loads((source / 'site/featured.json').read_text())
    if set(config) != {'reviewedOn', 'resources', 'software'}:
        raise ValueError('Featured configuration must contain reviewedOn, resources, software')
    date.fromisoformat(config['reviewedOn'])
    for kind, filename in [('resources', 'ontologies'), ('software', 'software')]:
        entries = config[kind]
        if not isinstance(entries, list) or len(entries) != 5:
            raise ValueError(f'{kind}: select exactly five entries')
        records = json.loads((baseline / f'data/{filename}.json').read_text())['items']
        ids = {r.get('wikidataId', '').rsplit('/', 1)[-1] for r in records}
        seen = set()
        seen_badges = set()
        for entry in entries:
            if not isinstance(entry, dict) or not set(entry) <= {'qid', 'badge'}:
                raise ValueError(f'{kind}: invalid entry')
            qid = entry.get('qid', '')
            if not re.fullmatch(r'Q[1-9][0-9]*', qid) or qid not in ids or qid in seen:
                raise ValueError(f'{kind}: unknown or duplicate live catalog ID {qid}')
            if 'badge' in entry and entry['badge'] not in BADGES:
                raise ValueError(f'{kind}: unknown badge {entry["badge"]}')
            if "badge" in entry:
                if entry["badge"] in seen_badges:
                    raise ValueError(f'{kind}: each badge may appear at most once')
                seen_badges.add(entry["badge"])
            seen.add(qid)
    return config


def protected(root):
    return {p: catalog.sha256_file(root / p)
            for p in catalog.deployed_files(root, include_manifest=True)
            if p not in {'site/' + name for name in ASSETS + OPTIONAL_ASSETS}
            and p != catalog.HOMEPAGE_MANIFEST_PATH and not is_private_path(p)}


def verify_baseline(baseline):
    # A historical snapshot must be verified with its own manifest policy:
    # newer privacy exclusions must not invalidate the original checksums.
    if (baseline / catalog.HOMEPAGE_MANIFEST_PATH).exists():
        catalog.verify_all_manifests(baseline)
        return
    subprocess.run([sys.executable, str(baseline / 'scripts/catalog_snapshot.py'),
                    'verify', '--root', str(baseline)], check=True, stdout=subprocess.DEVNULL)


def stage(source, baseline, destination):
    source, baseline, destination = (p.resolve() for p in (source, baseline, destination))
    if destination.exists():
        raise ValueError('Candidate destination must not already exist')
    for root in (source, baseline):
        if destination == root or root in destination.parents:
            raise ValueError('Candidate must be outside source and baseline')
    for name in assets(source):
        if not (source / 'site' / name).is_file() or (source / 'site' / name).is_symlink():
            raise ValueError(f'Missing or symlink homepage asset: {name}')
    verify_baseline(baseline)
    validate_selection(source, baseline)
    before = protected(baseline)
    catalog.prepare_staging(baseline, destination)
    for name in assets(source):
        shutil.copy2(source / 'site' / name, destination / 'site' / name)
    index = destination / 'site/index.html'
    content = index.read_text()
    for name in ('app.js', 'style.css', 'contribute.js'):
        digest = catalog.sha256_file(destination / 'site' / name)[:12]
        content, count = re.subn(r'(\./' + re.escape(name) + r')(?:\?v=[^"\s]+)?',
                                lambda m: m[1] + '?v=' + digest, content)
        if count != 1:
            raise ValueError(f'Expected one homepage reference to {name}, found {count}')
    index.write_text(content)
    if protected(destination) != before:
        raise ValueError('Homepage release changed protected catalog data or detail pages')
    previous = catalog.read_manifest(baseline)
    hashes = {f'site/{name}': catalog.sha256_file(destination / 'site' / name) for name in assets(source)}
    overlay = {
        'schemaVersion': '1.0.0',
        'catalogGenerationId': previous['generationId'],
        'catalogManifestSha256': catalog.sha256_file(destination / catalog.MANIFEST_PATH),
        'releaseId': catalog.canonical_artifact_digest(sorted(hashes.items())),
        'artifacts': [{'path': name, 'sha256': digest} for name, digest in sorted(hashes.items())],
    }
    (destination / catalog.HOMEPAGE_MANIFEST_PATH).write_text(json.dumps(overlay, indent=2) + '\n')
    manifest = previous
    catalog.verify_all_manifests(destination)
    return manifest


def verify_live(root, base_url):
    """Verify deployed homepage bytes as well as ordinary catalog smoke checks."""
    import time
    import requests
    for attempt in range(12):
        try:
            names = (*assets(root), 'homepage-manifest.json') if (root / catalog.HOMEPAGE_MANIFEST_PATH).exists() else assets(root)
            for name in names:
                url = base_url.rstrip('/') + '/' + ('' if name == 'index.html' else name)
                response = requests.get(url, params={'homepage_check': str(time.time_ns())}, timeout=20)
                response.raise_for_status()
                if hashlib.sha256(response.content).hexdigest() != catalog.sha256_file(root / 'site' / name):
                    raise ValueError(f'Live homepage asset does not match: {name}')
            response = requests.get(base_url.rstrip('/') + '/data/manifest.json', params={'homepage_check': str(time.time_ns())}, timeout=20)
            response.raise_for_status()
            if hashlib.sha256(response.content).hexdigest() != catalog.sha256_file(root / catalog.MANIFEST_PATH):
                raise ValueError('Live catalog manifest changed during homepage publication')
            return
        except (requests.RequestException, ValueError):
            if attempt == 11:
                raise
            time.sleep(5)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['stage', 'validate', 'classify', 'verify-live', 'rollback-baseline'])
    p.add_argument('--source', type=Path, default=Path('.'))
    p.add_argument('--baseline', type=Path)
    p.add_argument('--destination', type=Path)
    p.add_argument('--base')
    p.add_argument('--base-url')
    p.add_argument('--output-file', type=Path)
    args = p.parse_args()
    if args.command == 'rollback-baseline':
        print(rollback_baseline(args.source))
        return
    if args.command == 'classify':
        files = subprocess.check_output(['git', 'diff', '--name-only', args.base, 'HEAD'], cwd=args.source, text=True).splitlines()
        result = {'homepage_only': bool(files) and bool(set(files) & {'site/' + n for n in ASSETS}) and set(files) <= SCOPED_FILES}
    elif args.command == 'stage':
        result = {'generation_id': stage(args.source, args.baseline, args.destination)['generationId']}
    elif args.command == 'validate':
        validate_selection(args.source, args.baseline or args.source)
        result = {'valid': True}
    else:
        verify_live(args.source, args.base_url)
        result = {'live_verified': True}
    print(json.dumps(result))
    if args.output_file:
        with args.output_file.open('a') as f:
            for k, v in result.items():
                f.write(f'{k}={str(v).lower() if isinstance(v, bool) else v}\n')


if __name__ == '__main__':
    main()
