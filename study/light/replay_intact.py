"""Rescore the published intact-host observations offline, without simulation."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tarfile
import tempfile


RESULTS = Path(__file__).resolve().parent / 'results/intact'
# These pins do not come from the collection receipt or archived sidecar.
OUTER_SHA256 = 'ac9bc93e960ec29519fe892b0fcec63d625fb4071494b60a5be8363e80676432'
INNER_SHA256 = '51f762e4f86cf146bd085ae2ae6933ebc92d17e41edc3567af01453d52e9d76f'
SMOKE_SCORE_SHA256 = 'c96a19f43e75924b4ffb2f79371b97bc561893c4700bc176b2127aa268b18485'
SCREEN_SCORE_SHA256 = '00899a4c15499693141bcd09ff0f2f28a249dfc875603bbebc27b9c79ba59a22'
COUNTS = {'smoke': (27, 1), 'screen': (218, 6)}  # records, cue-on starts
ARMS = ('immutable', 'full', 'dim', 'fractional')


class ReplayError(Exception):
    pass


def need(ok, message):
    if not ok:
        raise ReplayError(message)


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def archive_index(archive, *, max_members, max_bytes):
    """Check every path and type before writing any member from this layer."""
    index = {}
    size = 0
    for item in archive:
        parts = item.name.split('/')
        need(all(p not in ('.', '..') and re.fullmatch(r'[A-Za-z0-9_.-]+', p) for p in parts),
             f'unsafe archive path: {item.name!r}')
        need(item.type in (tarfile.REGTYPE, tarfile.DIRTYPE) and not item.issparse(),
             f'unsupported archive member: {item.name}')
        need(item.name not in index, f'duplicate archive member: {item.name}')
        need(item.size >= 0 and (not item.isdir() or item.size == 0),
             f'invalid archive member size: {item.name}')
        index[item.name] = item
        size += item.size
        need(len(index) <= max_members and size <= max_bytes, 'archive exceeds safety limits')
    for name in index:
        parts = name.split('/')
        for i in range(1, len(parts)):
            parent = index.get('/'.join(parts[:i]))
            need(parent is None or parent.isdir(), f'archive file used as a parent: {name}')
    return index


def write_member(archive, item, path):
    # The caller uses only validated names and a fresh private directory.
    path.parent.mkdir(parents=True, exist_ok=True)
    with archive.extractfile(item) as src, path.open('xb') as dst:
        shutil.copyfileobj(src, dst, length=1 << 20)
    need(path.stat().st_size == item.size, f'truncated archive member: {item.name}')


def unpack_collection(raw, work):
    receipt = json.loads((raw / 'collection.json').read_bytes())
    expected = dict(sha256=OUTER_SHA256, guest_rc=0, logs_present=True,
                    results_hash_ok=True, results_present=True, verified=True)
    need(receipt == expected and type(receipt['guest_rc']) is int and all(
        receipt[k] is True for k in ('logs_present', 'results_hash_ok', 'results_present', 'verified')),
        'collection receipt does not match the successful collection')
    payload = work / 'results.tar.gz'
    with (raw / 'collect.tar.gz').open('rb') as stream:
        need(hashlib.file_digest(stream, 'sha256').hexdigest() == OUTER_SHA256,
             'outer collection SHA-256 mismatch')
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode='r:gz') as archive:
            index = archive_index(archive, max_members=10, max_bytes=24_000_000)
            files = {'logs/guest.err', 'logs/guest.log', 'logs/run.exit',
                     'results.tar.gz', 'results.tar.gz.sha256'}
            need(index.keys() == files | {'logs'} and index['logs'].isdir()
                 and all(index[name].isfile() for name in files), 'outer archive inventory mismatch')
            for name, want, label in (
                ('logs/run.exit', b'0\n', 'archived run.exit is not successful'),
                ('results.tar.gz.sha256', f'{INNER_SHA256}  results.tar.gz\n'.encode('ascii'),
                 'inner checksum sidecar mismatch'),
            ):
                item = index[name]
                with archive.extractfile(item) as src:
                    need(item.size == len(want) and src.read() == want, label)
            write_member(archive, index['results.tar.gz'], payload)
    need(sha256(payload) == INNER_SHA256, 'inner results SHA-256 mismatch')
    return payload


def unpack_results(payload, work):
    dirs = {'smoke-scored'}
    fixed_files = {'smoke-scored/score.json'}
    expected_groups = {}
    for mode, (records, starts) in COUNTS.items():
        dirs.add(mode)
        fixed_files.update({f'{mode}/manifest.json', f'{mode}/complete.json'})
        for category, count, suffix in (('records', records, '.json'), ('frames', records, '.npz'),
                                        ('starts', starts, '.npz')):
            parent = f'{mode}/{category}'
            dirs.add(parent)
            expected_groups[parent] = (count, suffix)
    with tarfile.open(payload, 'r:gz') as archive:
        index = archive_index(archive, max_members=520, max_bytes=40_000_000)
        actual_dirs = {name for name, item in index.items() if item.isdir()}
        actual_files = {name for name, item in index.items() if item.isfile()}
        need(actual_dirs == dirs and fixed_files <= actual_files, 'inner archive inventory mismatch')
        groups = Counter()
        for name in actual_files - fixed_files:
            parent, _, filename = name.rpartition('/')
            need(parent in expected_groups and filename.endswith(expected_groups[parent][1]),
                 f'inner archive inventory: unexpected {name}')
            groups[parent] += 1
        need(groups == {parent: count for parent, (count, _) in expected_groups.items()},
             'inner archive inventory: wrong record/frame/start counts')
        # The frozen scorer will check the exact IDs against the reconstructed roster.
        for name, item in index.items():
            if item.isfile():
                write_member(archive, item, work / name)


def compare_score(rebuilt, reference, expected_sha, mode):
    want = reference.read_bytes()
    need(hashlib.sha256(want).hexdigest() == expected_sha, f'{mode} score reference SHA-256 mismatch')
    result = rebuilt.read_bytes()
    need(result == want, f'{mode} score does not match archived bytes')
    return json.loads(result)


def print_readout(screen):
    dark = screen['screen_expected']
    assays = screen['assays_expected']
    passed = sum(row['pass_body'] for row in screen['screen'].values())
    qualified = screen['qualified']
    hosts = screen['selected']
    contrasts = screen['contrasts']
    n = len(contrasts)
    species = len({row['species'] for row in screen['screen'].values()})
    lit = n * len(ARMS)
    species_layouts = {(species, layout) for key in screen['dark_drift']
                       for species, _, layout in (key.split('__'),)}
    print(f'Screen: {dark} unlit starts ({passed} passed); {len(qualified)} of {species} species passed both starts.')
    print(f'Admitted: {", ".join(hosts)}.')
    print(f'Assay: {assays} assay records ({assays - lit} split dark twins and {lit} lit trials).')
    print(f"Immutable: {screen['immutable_evaluable']}/{n} evaluable trials; "
          f"{len(screen['consistent'])} of {len(species_layouts)} species/layouts met the all-starts, all-directions rule.")
    if screen['scientific_status'] == 'tested_no_consistent_intact_signal':
        print('The study found no consistent intact optical signal in these hosts and conditions.')
    print('Per lit arm: intact and evaluable trials, full-gate passes, and best whole closure.')
    print('Best is descriptive: both paths passed sampled body checks and track geometry was usable.')
    for arm in ARMS:
        rows = {key: value['comparisons'][arm] for key, value in contrasts.items()}
        intact = {key: row['whole']['lamp']['closure'] for key, row in rows.items()
                  if not row['body_failures'] and row['evaluable']}
        passes = sum(row['intact_signal'] for row in rows.values())
        best = max(sorted(intact), key=intact.__getitem__) if intact else None
        closure = f'{intact[best]:+.6%} ({best})' if best else 'none'
        print(f'  {arm}: {len(intact)}/{n} intact and evaluable; {passes}/{n} passed; best {closure}')
    print('Trials are nested within species and starts; layouts, directions and arms are not independent samples.')


def main(argv=None):
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    try:
        with tempfile.TemporaryDirectory(prefix='intact-replay-') as tmp:
            work = Path(tmp)
            payload = unpack_collection(RESULTS / 'raw', work)
            unpack_results(payload, work)
            print(f'Collection SHA-256: {OUTER_SHA256}\nResults SHA-256:    {INNER_SHA256}; run.exit=0')
            # Load only the checked-in scorer; source.tar.gz is not opened.
            from study.light.intact import score

            for mode, reference, digest in (
                ('smoke', work / 'smoke-scored/score.json', SMOKE_SCORE_SHA256),
                ('screen', RESULTS / 'scored/score.json', SCREEN_SCORE_SHA256),
            ):
                out = work / f'{mode}-replayed'
                need(score.main(['--input', str(work / mode), '--out', str(out)]) == 0,
                     f'{mode}: frozen scorer rejected the archive')
                rebuilt = compare_score(out / 'score.json', reference, digest, mode)
                need(rebuilt['mode'] == mode, f'{mode}: wrong score mode')
                print(f'{mode} score byte-for-byte match: {digest}')
                if mode == 'smoke':
                    count = rebuilt['screen_expected'] + rebuilt['assays_expected']
                    print(f'{count} smoke records excluded from scientific results (plumbing only).')
                else:
                    print_readout(rebuilt)
    except (ReplayError, OSError, tarfile.TarError, EOFError, ValueError, ImportError) as exc:
        print(f'intact replay FAILED: {exc}', file=sys.stderr)
        return 1
    print('Intact replay passed. No simulation was run.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
