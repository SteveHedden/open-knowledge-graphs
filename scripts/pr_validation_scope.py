#!/usr/bin/env python3
"""Conservative PR test routing. Unknown, empty, or mixed changes run full CI."""
import argparse
from pathlib import Path
import subprocess

MENTION_PATHS = frozenset({
    'jobs/catalog-mention-policy.json',
    'jobs/scripts/catalog_mentions.py',
    'jobs/tests/test_catalog_mentions.py',
    'jobs/tests/test_everyday_word_mentions.py',
    'jobs/tests/test_rdf_homonym_context.py',
})


def mentions_only(paths):
    paths = set(paths)
    return bool(paths) and paths <= MENTION_PATHS


def changed_paths(repository, base):
    # Include BOTH sides of renames: moving an unreviewed file into the allowlist
    # must not turn a mixed change into a fast-path change. NUL handles filenames.
    raw = subprocess.check_output([
        'git', '-C', str(repository), 'diff', '--no-renames', '--name-only', '-z',
        base, 'HEAD',
    ])
    return raw.decode('utf-8').rstrip('\0').split('\0') if raw else []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', type=Path, default=Path('.'))
    parser.add_argument('--base', required=True)
    parser.add_argument('--output-file', type=Path, required=True)
    args = parser.parse_args()
    result = mentions_only(changed_paths(args.repository, args.base))
    with args.output_file.open('a') as output:
        output.write(f'mentions_only={str(result).lower()}\n')


if __name__ == '__main__':
    main()
