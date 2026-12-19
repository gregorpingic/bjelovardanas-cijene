"""Test omotača crawlera s lažnim modelom trgovine: python3 -I server/cijene/test_regional_crawl.py"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from regional_crawl import DropList, patch_store  # noqa: E402


class Store:
    def __init__(self, city="", zipcode="", items=None):
        self.city = city
        self.zipcode = zipcode
        self.items = list(items or [])


class RegionalCrawlTest(unittest.TestCase):
    def test_trgovine_izvan_regije_ne_drze_proizvode(self):
        class S(Store):
            pass

        patch_store(S, ["43"], {"bjelovar"})
        bj = S(city="Bjelovar", zipcode="43000", items=[1, 2])
        zg = S(city="Zagreb", zipcode="10000", items=[1, 2])
        self.assertEqual(bj.items, [1, 2])
        self.assertEqual(zg.items, [])
        zg.items.extend([3, 4])
        zg.items = [5]
        zg.items.append(6)
        self.assertEqual(list(zg.items), [])
        bj.items.append(3)
        self.assertEqual(bj.items, [1, 2, 3])

    def test_grad_postavljen_naknadno(self):
        class S(Store):
            pass

        patch_store(S, ["43"], {"bjelovar"})
        s = S()
        self.assertIsInstance(s.items, DropList)
        s.city = "Bjelovar"
        s.items.append(1)
        self.assertEqual(s.items, [1])


if __name__ == "__main__":
    unittest.main()
