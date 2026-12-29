"""Offline replay checks: python -B -m unittest study.light.test_replay_intact."""

import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SCORE = ROOT / 'study/light/results/intact/scored/score.json'


def make_tar(path, entries):
    with tarfile.open(path, 'w:gz') as archive:
        for name, kind, data in entries:
            item = tarfile.TarInfo(name)
            item.type = kind
            item.size = len(data)
            archive.addfile(item, io.BytesIO(data))


class ReplayTests(unittest.TestCase):
    def test_published_replay(self):
        run = subprocess.run([sys.executable, '-EsB', '-m', 'study.light.replay_intact'],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        for text in ('27 smoke records excluded', '62 unlit starts', '156 assay records',
                     '3 of 31 species passed both starts', '0 of 6 species/layouts',
                     'immutable: 30/36', 'full: 30/36', 'dim: 32/36', 'fractional: 31/36',
                     '+0.891375%', '+0.547367%', '+0.664195%', '+0.698705%',
                     'not independent', 'c96a19f43e75924b4ffb2f79371b97bc561893c4700bc176b2127aa268b18485',
                     '00899a4c15499693141bcd09ff0f2f28a249dfc875603bbebc27b9c79ba59a22'):
            self.assertIn(text, run.stdout)

    def test_outer_digest_is_independent_of_receipt(self):
        from study.light import replay_intact as replay

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            (raw / 'collect.tar.gz').write_bytes(b'changed archive')
            good = dict(sha256=replay.OUTER_SHA256, guest_rc=0, logs_present=True,
                        results_hash_ok=True, results_present=True, verified=True)
            for receipt, error in ((good, 'outer collection SHA-256'),
                                   (dict(good, sha256=hashlib.sha256(b'changed archive').hexdigest()),
                                    'collection receipt'),
                                   (dict(good, guest_rc=False), 'collection receipt')):
                with self.subTest(error=error):
                    (raw / 'collection.json').write_text(json.dumps(receipt))
                    with self.assertRaisesRegex(replay.ReplayError, error):
                        replay.unpack_collection(raw, raw)
                    self.assertFalse((raw / 'results.tar.gz').exists())

    def test_outer_inventory_exit_and_inner_digest(self):
        from study.light import replay_intact as replay

        for changes, error in (({'logs/run.exit': b'1\n'}, 'run.exit'),
                               ({'other': b''}, 'outer archive inventory'),
                               ({'logs/guest.err': None}, 'outer archive inventory'),
                               ({'results.tar.gz.sha256': b'wrong'}, 'checksum sidecar'),
                               ({}, 'inner results SHA-256')):
            with self.subTest(error=error), tempfile.TemporaryDirectory() as tmp:
                raw = Path(tmp)
                files = {'logs/guest.err': b'', 'logs/guest.log': b'', 'logs/run.exit': b'0\n',
                         'results.tar.gz': b'not the published inner payload',
                         'results.tar.gz.sha256': f'{replay.INNER_SHA256}  results.tar.gz\n'.encode()}
                files.update(changes)
                entries = [('logs', tarfile.DIRTYPE, b'')]
                entries.extend((name, tarfile.REGTYPE, data) for name, data in files.items() if data is not None)
                archive = raw / 'collect.tar.gz'
                make_tar(archive, entries)
                digest = hashlib.sha256(archive.read_bytes()).hexdigest()
                (raw / 'collection.json').write_text(json.dumps(dict(
                    sha256=digest, guest_rc=0, logs_present=True, results_hash_ok=True,
                    results_present=True, verified=True)))
                with patch.object(replay, 'OUTER_SHA256', digest):
                    with self.assertRaisesRegex(replay.ReplayError, error):
                        replay.unpack_collection(raw, raw)

    def test_unsafe_inner_inventory_is_rejected_before_writing(self):
        from study.light import replay_intact as replay

        file = ('screen/manifest.json', tarfile.REGTYPE, b'{}')
        for extras, error in (([file], 'duplicate archive member'),
                              ([('../escape', tarfile.REGTYPE, b'')], 'unsafe archive path'),
                              ([('/absolute', tarfile.REGTYPE, b'')], 'unsafe archive path'),
                              ([('screen\\evil', tarfile.REGTYPE, b'')], 'unsafe archive path'),
                              ([('screen/starts', tarfile.SYMTYPE, b'')], 'unsupported archive member'),
                              ([('screen/starts', tarfile.LNKTYPE, b'')], 'unsupported archive member'),
                              ([('screen/manifest.json/child', tarfile.REGTYPE, b'')], 'used as a parent'),
                              ([('screen/extra.py', tarfile.REGTYPE, b'')], 'inner archive inventory'),
                              ([], 'inner archive inventory')):
            with self.subTest(extras=extras), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                payload = work / 'results.tar.gz'
                make_tar(payload, [file, *extras])
                with self.assertRaisesRegex(replay.ReplayError, error):
                    replay.unpack_results(payload, work)
                self.assertEqual(set(work.iterdir()), {payload})

    def test_score_reference_and_byte_comparison(self):
        from study.light import replay_intact as replay

        with tempfile.TemporaryDirectory() as tmp:
            rebuilt = Path(tmp) / 'score.json'
            rebuilt.write_bytes(SCORE.read_bytes())
            replay.compare_score(rebuilt, SCORE, replay.SCREEN_SCORE_SHA256, 'screen')
            with rebuilt.open('ab') as stream:
                stream.write(b'\n')
            with self.assertRaisesRegex(replay.ReplayError, 'does not match archived bytes'):
                replay.compare_score(rebuilt, SCORE, replay.SCREEN_SCORE_SHA256, 'screen')
            with self.assertRaisesRegex(replay.ReplayError, 'reference SHA-256 mismatch'):
                replay.compare_score(rebuilt, rebuilt, replay.SCREEN_SCORE_SHA256, 'screen')


if __name__ == '__main__':
    unittest.main()
