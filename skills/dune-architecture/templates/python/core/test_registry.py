import unittest
from pathlib import Path

import features
from core.registry import load_features


class RegistryTest(unittest.TestCase):
    def test_finds_every_feature_folder(self) -> None:
        folders = [path.parent for path in Path(features.__path__[0]).glob("*/entrypoint.py")]
        self.assertEqual(len(load_features()), len(folders))
