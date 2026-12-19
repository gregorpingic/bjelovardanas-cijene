"""Testovi filtra regije: python3 -I server/cijene/test_filter_region.py"""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from filter_region import filter_day  # noqa: E402


def write(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def store(sid: str, city: str, zipcode: str) -> dict[str, str]:
    return {"store_id": sid, "type": "supermarket", "address": "x", "city": city, "zipcode": zipcode}


def price(sid: str, pid: str) -> dict[str, str]:
    return {"store_id": sid, "product_id": pid, "price": "1.00"}


class FilterRegionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.day = Path(self.tmp.name) / "2026-11-19"
        write(self.day / "konzum/stores.csv", [store("1", "Bjelovar", "43000"), store("2", "Zagreb", "10000"), store("3", "Čazma", "")])
        write(self.day / "konzum/prices.csv", [price("1", "a"), price("2", "a"), price("3", "b")])
        write(self.day / "konzum/products.csv", [{"product_id": "a"}, {"product_id": "b"}])
        write(self.day / "ribola/stores.csv", [store("9", "Split", "21000")])
        write(self.day / "ribola/prices.csv", [price("9", "a")])

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_bjelovar(self) -> None:
        report = filter_day(self.day, {"REGION": "bjelovar"})
        self.assertEqual(report, {"konzum": (3, 2), "ribola": (1, 0)})
        self.assertEqual([r["store_id"] for r in read(self.day / "konzum/stores.csv")], ["1", "3"])
        self.assertEqual([r["store_id"] for r in read(self.day / "konzum/prices.csv")], ["1", "3"])
        self.assertEqual(len(read(self.day / "konzum/products.csv")), 2)
        self.assertFalse((self.day / "ribola").exists())

    def test_hrvatska_bez_filtra(self) -> None:
        report = filter_day(self.day, {"REGION": "hrvatska"})
        self.assertEqual(report, {"konzum": (3, 3), "ribola": (1, 1)})
        self.assertEqual(len(read(self.day / "konzum/prices.csv")), 3)

    def test_dodatni_prefiksi_i_gradovi(self) -> None:
        report = filter_day(self.day, {"REGION": "bjelovar", "REGION_ZIPS": "43,10", "REGION_CITIES": ""})
        self.assertEqual(report["konzum"], (3, 3))

    def test_nepoznata_regija(self) -> None:
        with self.assertRaises(SystemExit):
            filter_day(self.day, {"REGION": "mars"})


if __name__ == "__main__":
    unittest.main()
