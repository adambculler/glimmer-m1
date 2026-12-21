import hashlib
import json
from pathlib import Path
import tempfile
import unittest


class Identity(unittest.TestCase):
    def test_fails_closed_on_changed_backend(self):
        from trial import backend_identity
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            self.assertIsNone(backend_identity(folder))
            file=folder/'libggml-metal.1.3.0.dylib'
            file.write_bytes(b'fixture')
            sha=hashlib.sha256(file.read_bytes()).hexdigest()
            meta=folder/'metal-build.json'
            meta.write_text(json.dumps(dict(variant='wide',sha256=sha,standalone=True)))
            self.assertEqual(backend_identity(folder),('wide',sha))
            file.write_bytes(b'different')
            with self.assertRaises(ValueError):
                backend_identity(folder)
