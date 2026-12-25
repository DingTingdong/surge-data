"""Compare local build HTML and every data artifact from two isolated builds."""

import argparse
import gzip
from hashlib import file_digest
from pathlib import Path


def logical_digest(path):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def files(root):
    return {path.relative_to(root) for path in (root / 'data').rglob('*') if path.is_file()} | {Path('docs/index.html')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline', 'optimized'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    before, after = files(args.baseline), files(args.optimized)
    if before != after:
        parser.exit(1, f'Differing file sets: {sorted(before ^ after)}\n')
    different = []
    for name in sorted(before):
        if logical_digest(args.baseline / name) != logical_digest(args.optimized / name):
            different.append(name)
    if different:
        parser.exit(1, f'Differing contents: {different}\n')
    print(f'{len(before)} files match including complete HTML; gzip compared after decompression')


if __name__ == '__main__':
    main()
