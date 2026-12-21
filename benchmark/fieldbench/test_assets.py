from pathlib import Path
import hashlib
import tempfile
import unittest


class AssetTest(unittest.TestCase):
    def test_identical_distributions_required(self):
        from verify_assets import check_packages
        wanted=['Some-Tool==0.1rc4','Example.Item==9.0']
        active=['example_item==9.0','some-tool==0.1rc4']
        self.assertEqual(check_packages(wanted,active),2)
        for changed in (active[:1],active+['extra==2'],active+active,active[:1]+['some-tool==0.1rc5'],[]):
            with self.assertRaises(ValueError):
                check_packages(wanted,changed)
        with self.assertRaises(ValueError):
            check_packages(['some_tool>=1.0'],active)

    def test_drift_or_traversal_rejected(self):
        from verify_assets import check_list
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            a=root/'one.bin'
            a.write_bytes(b'fixture')
            good=hashlib.sha256(a.read_bytes()).hexdigest()+'  one.bin'
            self.assertEqual(check_list(root,[good]),1)
            for bad in ['bad',good.replace('one','../one'),good.replace('one','/one'),good.replace('one','no')]:
                with self.assertRaises(ValueError):
                    check_list(root,[bad])
            with self.assertRaises(ValueError):
                check_list(root,[good,good])
            a.write_bytes(b'altered')
            with self.assertRaises(ValueError):
                check_list(root,[good])
            with self.assertRaises(ValueError):
                check_list(root,[])
