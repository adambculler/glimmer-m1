"""Tests for reviewing another operator's own runs. No model requests."""
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import summarize as s


class LocalReport(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.work = self.base / 'trial'
        self.cfg = self.work / 'configs'
        self.cfg.mkdir(parents=True)
        self.dest = self.base / 'new-tables'
        self.log = self.work / 'ledger.jsonl'
        self.log.touch()

    def reserve(self, label):
        suite, profile = s.validate.roster()[label]
        record = dict(suite=suite, engine=profile.split(':')[0],
                      config=asdict(s.run.compare.choose(profile)[1]))
        path = self.cfg / (label + '.json')
        path.write_text(json.dumps(record), encoding='utf-8')
        return path

    def test_no_relative_paths_or_overlap(self):
        for source, target in [(Path('trial'), self.dest), (self.work, Path('new')),
                               (s.ROOT, self.dest), (self.work, s.ROOT / 'new'),
                               (self.work, self.work / 'new'), (self.work, self.base),
                               (self.work, self.base / 'missing' / 'new')]:
            with self.subTest(pair=(source, target)), self.assertRaises(ValueError):
                s.locations(source, target)
        s.locations(self.work, self.dest)
        self.assertFalse(self.dest.exists())

    def test_no_symlink_or_existing_destination(self):
        self.dest.symlink_to(self.work, target_is_directory=True)
        with self.assertRaises(ValueError):
            s.locations(self.work, self.dest)
        with self.assertRaises(ValueError):
            s.locations(self.dest, self.base / 'other')
        self.dest.unlink()
        self.dest.mkdir()
        with self.assertRaises(ValueError):
            s.locations(self.work, self.dest)

    def test_no_unrecognized_or_altered_reservations(self):
        with self.assertRaises(ValueError):
            s.read_run(self.work)
        p = self.reserve(next(iter(s.validate.roster())))
        p.rename(self.cfg / 'other.json')
        with self.assertRaises(ValueError):
            s.read_run(self.work)
        (self.cfg / 'other.json').rename(p)
        p.write_text('{}', encoding='utf-8')
        with self.assertRaises(ValueError):
            s.read_run(self.work)

    def test_no_linked_or_empty_ledger(self):
        self.reserve(next(iter(s.validate.roster())))
        with self.assertRaises(ValueError):
            s.read_run(self.work)
        other = self.base / 'linked'
        self.log.rename(other)
        self.log.symlink_to(other)
        with self.assertRaises(ValueError):
            s.read_run(self.work)

    def test_closed_records_regenerate_every_table(self):
        # Only real shipped measurements; test reservations come from the locked plan.
        recorded = s.ROOT / 'records'
        labels = json.loads((recorded / 'reservations.json').read_bytes())
        self.assertTrue(labels)
        for name in reversed(labels):
            self.reserve(name)
        self.log.write_bytes((recorded / 'confirmation.jsonl').read_bytes())
        events, recovered = s.read_run(self.work)
        self.assertEqual(recovered, labels)
        self.assertTrue(events)
        report = s.summarize(self.work, self.dest)
        self.assertEqual(report['reserved'], len(labels))
        self.assertEqual({p.name for p in self.dest.iterdir()}, set(s.tables.FILES))
        for name in s.tables.FILES:
            self.assertEqual((s.ROOT / 'confirmation' / name).read_bytes(),
                             (self.dest / name).read_bytes(), name)
        with self.assertRaises(ValueError):
            s.summarize(self.work, self.dest)
