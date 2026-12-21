import os
import unittest
import importlib.util


class CompareTests(unittest.TestCase):
    def test_selection(self):
        self.assertIsNotNone(importlib.util.find_spec('compare'), 'engine comparison missing')
        from compare import choose
        from trial import Session, Config
        from metal_runner import MetalSession
        classic = choose('installed:base')
        self.assertEqual(classic[0],Session)
        self.assertEqual(classic[1],Config())
        self.assertEqual(choose('b13547:base')[1],classic[1])
        self.assertEqual(choose('b13550:d3')[1].drafts,3)
        for key in ('stock','wide','clean','shape2'):
            self.assertEqual(choose(key+':base'),classic)
        self.assertEqual(choose('meta:base')[0],MetalSession)
        self.assertEqual(choose('meta:plain')[1].drafts,0)
        self.assertEqual(choose('meta:q4')[1].kv,'q4_gs32_zpf16')
        with self.assertRaises(ValueError):
            choose('other:base')
        with self.assertRaises(ValueError):
            choose('meta:not_real')
