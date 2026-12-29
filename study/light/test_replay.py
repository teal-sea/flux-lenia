import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from study.light import replay as R


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='light-test-')))
        self.raw = self.work / 'raw'
        self.raw.mkdir()
        self.collection = self.raw / 'collect.tar.gz'

    def fixture(self, *, payload=b'inner', code=b'0\n', corrupt=False):
        inner = hashlib.sha256(b'inner').hexdigest()
        with tarfile.open(self.collection, 'w:gz') as t:
            entries = {'logs/guest.log': b'', 'logs/guest.err': b'', 'logs/run.exit': code,
                       'results.tar.gz': payload,
                       'results.tar.gz.sha256': f'{inner}  results.tar.gz\n'.encode()}
            for k, v in entries.items():
                item = tarfile.TarInfo(k)
                item.size = len(v)
                t.addfile(item, io.BytesIO(v))
        outer = R.sha(self.collection)
        if corrupt:
            with self.collection.open('ab') as stream:
                stream.write(b'corrupted')
        receipt = dict(sha256=outer, guest_rc=0, logs_present=True, results_hash_ok=True,
                       results_present=True, verified=True)
        (self.raw / 'collection.json').write_text(json.dumps(receipt))
        return self.enterContext(patch.dict(R.COLLECTIONS, {'fixture': (outer, inner, 0, 0)}))

    def test_intact(self):
        self.fixture()
        self.assertEqual(R.open_payload('fixture', self.raw, self.work).read_bytes(), b'inner')

    def test_outer_corruption(self):
        self.fixture(corrupt=True)
        with self.assertRaisesRegex(R.ReplayError, 'outer collection SHA-256 mismatch'):
            R.open_payload('fixture', self.raw, self.work)
        self.assertFalse((self.work / 'results.tar.gz').exists())

    def test_inner_corruption_even_with_matching_outer(self):
        self.fixture(payload=b'changed')
        with self.assertRaisesRegex(R.ReplayError, 'inner results SHA-256 mismatch'):
            R.open_payload('fixture', self.raw, self.work)

    def test_unsuccessful_exit_even_with_matching_receipt(self):
        self.fixture(code=b'1\n')
        with self.assertRaisesRegex(R.ReplayError, 'run.exit is not successful'):
            R.open_payload('fixture', self.raw, self.work)

    def test_unsafe_members(self):
        cases = [(('../bad', tarfile.REGTYPE),), (('/bad', tarfile.REGTYPE),),
                 (('link', tarfile.SYMTYPE),), (('hard', tarfile.LNKTYPE),),
                 (('fifo', tarfile.FIFOTYPE),), (('same', tarfile.REGTYPE),)*2,
                 (('parent', tarfile.REGTYPE), ('parent/child', tarfile.REGTYPE))]
        for entries in cases:
            with self.subTest(entries=entries):
                stream = io.BytesIO()
                with tarfile.open(fileobj=stream, mode='w') as t:
                    for name, kind in entries:
                        item = tarfile.TarInfo(name)
                        item.type = kind
                        t.addfile(item)
                stream.seek(0)
                with tarfile.open(fileobj=stream, mode='r|') as t:
                    with self.assertRaises(R.ReplayError):
                        list(R.members(t, byte_limit=100, count_limit=10))


if __name__ == '__main__':
    unittest.main()
