import hashlib
from pathlib import Path
import tempfile
from unittest import TestCase


class Review(TestCase):
    def test_manifest_checks_all_listed_files_and_required_inputs(self):
        from review import verify
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            (root/'data').mkdir()
            item=root/'data'/'document.txt'
            item.write_bytes(b'fixture')
            manifest=root/'SHA256SUMS'
            line=hashlib.sha256(item.read_bytes()).hexdigest()+'  data/document.txt\n'
            manifest.write_text(line)
            required={'data/document.txt'}
            self.assertEqual(verify(root,required),1)
            with self.assertRaises(ValueError):
                verify(root,required|{'omitted.py'})
            for bad in ('',line*2,'bad',line.replace('data/','data/../data/'),
                        line.replace('data/','/data/'),line.replace('data/','data//')):
                manifest.write_text(bad)
                with self.assertRaises(ValueError):
                    verify(root,required)
            manifest.write_text(line)
            item.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'mismatch'):
                verify(root,required)
            item.rename(root/'saved')
            item.symlink_to(root/'saved')
            with self.assertRaisesRegex(ValueError,'regular'):
                verify(root,required)
            (root/'link').symlink_to(root/'data',target_is_directory=True)
            manifest.write_text(line.replace('data/','link/'))
            with self.assertRaises(ValueError):
                verify(root,{'link/document.txt'})

    def test_exact_byte_comparison_names_missing_or_changed_tables(self):
        from review import compare
        with tempfile.TemporaryDirectory() as work:
            a=Path(work)/'a'; b=Path(work)/'b'
            a.mkdir(); b.mkdir()
            for d in (a,b):
                (d/'sample.csv').write_bytes(b'data\r\n')
            compare(a,b,('sample.csv',))
            (b/'sample.csv').write_bytes(b'data\n')
            with self.assertRaisesRegex(ValueError,'sample.csv'):
                compare(a,b,('sample.csv',))
            with self.assertRaisesRegex(ValueError,'missing.csv'):
                compare(a,b,('missing.csv',))
