#!/usr/bin/env python3
"""
Filtrira dnevni izlaz crawlera (output/YYYY-MM-DD/<lanac>/{stores,prices}.csv)
na trgovine iz odabrane regije, prije uvoza u bazu. products.csv ostaje cijeli
(mali je i treba za pretragu).

Regija se bira varijablom REGION (iz .env):
  REGION=bjelovar-grad  samo grad Bjelovar (43000)
  REGION=bjelovar   Bjelovarsko-bilogorska županija (poštanski brojevi 43xxx)
  REGION=hrvatska   bez filtra, cijela Hrvatska

Dodatno (neobavezno):
  REGION_ZIPS=43,48260        prefiksi poštanskih brojeva (zamjenjuju zadane za regiju)
  REGION_CITIES=Križevci      gradovi za trgovine bez poštanskog broja (dodaju se zadanima)

Samo standardna biblioteka; pokreće se na hostu: python3 -I filter_region.py <mapa-datuma>
"""
from __future__ import annotations

import csv
import os
import sys
import unicodedata
from pathlib import Path

REGIONS: dict[str, dict[str, list[str]] | None] = {
    "hrvatska": None,
    # Bjelovarsko-bilogorska županija (vlasnica 14. 12. 2026.: samo trgovine u BBŽ). Poštanski brojevi 43xxx;
    # gradovi, općine i veća naselja za lance bez poštanskog broja u cjeniku (Studenac).
    "bjelovar": {
        "zips": ["43"],
        "cities": [
            "Bjelovar", "Čazma", "Daruvar", "Garešnica", "Grubišno Polje",
            "Berek", "Dežanovac", "Đulovac", "Hercegovac", "Ivanska", "Kapela", "Končanica", "Nova Rača", "Rovišće",
            "Severin", "Sirač", "Šandrovac", "Štefanje", "Velika Pisanica", "Velika Trnovitica", "Veliki Grđevac",
            "Veliko Trojstvo", "Zrinski Topolovac",
            "Ždralovi", "Gudovac", "Kokinac", "Galovac", "Brezovac", "Klokočevac", "Prgomelje", "Predavac",
            "Gornje Plavnice", "Donje Plavnice", "Velike Sredice", "Male Sredice", "Prespa", "Hrgovljani", "Malo Korenovo",
            "Veliko Korenovo", "Trnovitički Popovac", "Veliki Zdenci", "Ciglena", "Tomaš", "Letičani", "Daruvarski Brestovac",
            "Donji Daruvar", "Badljevina", "Uljanik", "Trojeglava", "Dišnik", "Vukovje", "Narta",
            "Vagovina", "Dapci", "Kašljavac", "Bulinac", "Veliki Bastaji", "Mali Bastaji", "Zrinski Topolovac",
            "Rovišće", "Predavac", "Kapela", "Gornji Draganec", "Donji Draganec"
        ],
    },
    # Samo grad Bjelovar.
    "bjelovar-grad": {
        "zips": ["43000"],
        "cities": ["Bjelovar"],
    },
}


def fold(s: str) -> str:
    s = s.strip().lower().replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))


def region_rules(env: dict[str, str]) -> tuple[list[str], set[str]] | None:
    """Vraća (prefiksi poštanskih brojeva, gradovi) ili None za cijelu Hrvatsku."""
    name = env.get("REGION", "bjelovar").strip().lower() or "bjelovar"
    if name not in REGIONS:
        raise SystemExit(f"Nepoznata regija REGION={name!r}. Moguće: {', '.join(REGIONS)}")
    base = REGIONS[name]
    if base is None:
        return None
    zips = [z.strip() for z in env.get("REGION_ZIPS", "").split(",") if z.strip()] or base["zips"]
    cities = {fold(c) for c in base["cities"]}
    cities |= {fold(c) for c in env.get("REGION_CITIES", "").split(",") if c.strip()}
    return zips, cities


# Lanci s istim cjenikom za cijelu Hrvatsku (jedna „trgovina” bez adrese): uvijek u regiji.
NATIONAL_CHAINS = {"dm"}


def store_in_region(row: dict[str, str], zips: list[str], cities: set[str]) -> bool:
    zipcode = (row.get("zipcode") or "").strip()
    if zipcode:
        return any(zipcode.startswith(z) for z in zips)
    return fold(row.get("city") or "") in cities


def _rewrite(path: Path, keep) -> tuple[int, int]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        rows = list(reader)
    kept = [r for r in rows if keep(r)]
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(kept)
    tmp.replace(path)
    return len(rows), len(kept)


def filter_day(day: Path, env: dict[str, str]) -> dict[str, tuple[int, int]]:
    """Filtrira sve lance u mapi dana. Vraća {lanac: (trgovina prije, poslije)}."""
    rules = region_rules(env)
    report: dict[str, tuple[int, int]] = {}
    for chain in sorted(p for p in day.iterdir() if p.is_dir()):
        stores, prices = chain / "stores.csv", chain / "prices.csv"
        if not stores.exists():
            continue
        if rules is None:
            with stores.open(encoding="utf-8") as f:
                n = max(sum(1 for _ in f) - 1, 0)
            report[chain.name] = (n, n)
            continue
        zips, cities = rules
        ids: set[str] = set()

        def keep_store(r: dict[str, str]) -> bool:
            if chain.name in NATIONAL_CHAINS or store_in_region(r, zips, cities):
                ids.add(r["store_id"])
                return True
            return False

        before, after = _rewrite(stores, keep_store)
        if prices.exists():
            _rewrite(prices, lambda r: r["store_id"] in ids)
        if after == 0:
            # Lanac bez trgovina u regiji: ne uvozi se uopće.
            for p in chain.iterdir():
                p.unlink()
            chain.rmdir()
        report[chain.name] = (before, after)
    return report


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Upotreba: filter_region.py output/YYYY-MM-DD")
    day = Path(sys.argv[1])
    if not day.is_dir():
        raise SystemExit(f"Nema mape {day}")
    report = filter_day(day, dict(os.environ))
    total = sum(a for _, a in report.values())
    for chain, (b, a) in report.items():
        print(f"  {chain}: {a} od {b} trgovina")
    print(f"Regija {os.environ.get('REGION', 'bjelovar')}: {total} trgovina u {sum(1 for _, a in report.values() if a)} lanaca")


if __name__ == "__main__":
    main()
