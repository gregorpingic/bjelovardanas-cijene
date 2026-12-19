"""
Pokreće crawler cijene-api tako da trgovine izvan regije (REGION) ne drže
proizvode u memoriji. Bez toga crawler za veliki lanac (Konzum: ~700 trgovina)
drži cjenike cijele Hrvatske u RAM-u i sruši server od 4 GB.

Kod cijene-api se ne mijenja: trgovini izvan regije (po poštanskom broju ili
gradu, ista pravila kao filter_region.py) popis proizvoda zamijeni se popisom
koji odbacuje sve što se doda. Cjenik se i dalje preuzme i pročita, ali se
odmah otpusti. filter_region.py nakon crawla svejedno uklanja te trgovine.

Pokretanje u crawler kontejneru (alati su montirani na /tools):
  uv run --no-sync python /tools/regional_crawl.py -d YYYY-MM-DD -z false /app/output
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.getcwd())  # /app: paket crawler

from filter_region import NATIONAL_CHAINS, region_rules, store_in_region  # noqa: E402


class DropList(list):
    """Popis koji ništa ne zadržava."""

    def append(self, _item) -> None:
        pass

    def extend(self, _items) -> None:
        pass

    def insert(self, _index, _item) -> None:
        pass

    def __iadd__(self, _items):
        return self


def patch_store(store_cls, zips: list[str], cities: set[str]) -> None:
    def outside(store) -> bool:
        if (getattr(store, "chain", "") or "") in NATIONAL_CHAINS:
            return False
        return not store_in_region({"zipcode": getattr(store, "zipcode", "") or "", "city": getattr(store, "city", "") or ""}, zips, cities)

    orig_init = store_cls.__init__
    orig_setattr = store_cls.__setattr__

    def __init__(self, *args, **kwargs):
        orig_init(self, *args, **kwargs)
        if outside(self):
            object.__setattr__(self, "items", DropList())

    def __setattr__(self, name, value):
        if name == "items" and outside(self):
            value = DropList()
        orig_setattr(self, name, value)
        # Grad ili poštanski broj postavljen naknadno: trgovina u regiji opet prima proizvode.
        if name in ("zipcode", "city") and isinstance(getattr(self, "items", None), DropList) and not outside(self):
            object.__setattr__(self, "items", [])

    store_cls.__init__ = __init__
    store_cls.__setattr__ = __setattr__


# Pristojno preuzimanje (nakon blokade Hetznera 20. 11. 2026.): pauza između dva
# zahtjeva istom poslužitelju i manje ponavljanja. Lanci koji traže više (Konzum,
# Boso) zadržavaju svoje veće vrijednosti.
MIN_DELAY = float(os.environ.get("CRAWL_MIN_DELAY", "0.5"))
MAX_RETRIES = int(os.environ.get("CRAWL_MAX_RETRIES", "3"))


def polite_crawling() -> None:
    from crawler.store import base

    for cls in [base.BaseCrawler, *_subclasses(base.BaseCrawler)]:
        if "REQUEST_DELAY" in cls.__dict__ or cls is base.BaseCrawler:
            cls.REQUEST_DELAY = max(cls.__dict__.get("REQUEST_DELAY", 0.0), MIN_DELAY)
        if "MAX_RETRIES" in cls.__dict__ or cls is base.BaseCrawler:
            cls.MAX_RETRIES = min(cls.__dict__.get("MAX_RETRIES", MAX_RETRIES), MAX_RETRIES)


def _subclasses(cls):
    import importlib
    import pkgutil

    import crawler.store as pkg

    for m in pkgutil.iter_modules(pkg.__path__):
        try:
            importlib.import_module(f"crawler.store.{m.name}")
        except Exception:  # noqa: BLE001 – modul koji se ne učita ne smije srušiti crawl
            pass
    out, todo = [], list(cls.__subclasses__())
    while todo:
        c = todo.pop()
        out.append(c)
        todo.extend(c.__subclasses__())
    return out


# Kada je koji lanac objavio cjenik: zaglavlje Last-Modified datoteka koje ionako
# preuzimamo (bez dodatnih zahtjeva). Na kraju se ispiše po poslužitelju.
PUBLISHED: dict[str, list[str]] = {}
REQUESTS: dict[str, int] = {}


def record_publish_times() -> None:
    import httpx

    orig_send = httpx.Client.send

    def send(self, request, *args, **kwargs):
        response = orig_send(self, request, *args, **kwargs)
        host = request.url.host
        REQUESTS[host] = REQUESTS.get(host, 0) + 1
        lm = response.headers.get("last-modified")
        if lm:
            PUBLISHED.setdefault(host, []).append(lm)
        return response

    httpx.Client.send = send


def print_summary() -> None:
    from email.utils import parsedate_to_datetime
    from zoneinfo import ZoneInfo

    zg = ZoneInfo("Europe/Zagreb")
    print("--- zahtjevi i vrijeme objave (Last-Modified, Zagreb) ---", flush=True)
    for host in sorted(REQUESTS):
        times = []
        for lm in PUBLISHED.get(host, []):
            try:
                times.append(parsedate_to_datetime(lm).astimezone(zg))
            except (TypeError, ValueError):
                pass
        span = f"{min(times):%Y-%m-%d %H:%M} – {max(times):%H:%M}" if times else "bez Last-Modified"
        print(f"  {host}: {REQUESTS[host]} zahtjeva, objava {span}", flush=True)


# Trgovine koje karta trgovina izvornog projekta još nema: lanac → šifra → (ulica, grad, poštanski broj).
EXTRA_STORES: dict[str, dict[str, tuple[str, str, str]]] = {
    "bipa": {
        "P-7505": ("Petra Preradovića 7", "Bjelovar", "43000"),
        "P-7517": ("Vlahe Paljetka 5A", "Bjelovar", "43000"),
    },
}


def only_region_downloads(zips: list[str], cities: set[str]) -> None:
    """
    Lanci koji objavljuju cjenik po trgovini: s popisa se uklone trgovine izvan
    regije PRIJE preuzimanja (iz naziva datoteke ili adrese), pa se skidaju samo
    cjenici trgovina u gradu. Eurospin i Studenac objavljuju jednu datoteku za
    sve trgovine (jedan zahtjev), KTC ima stranicu po poslovnici.
    """
    import logging
    from os.path import basename
    from urllib.parse import unquote

    from filter_region import fold

    log = logging.getLogger("regija")

    def inside(store) -> bool:
        if store is None:
            return False
        return store_in_region({"zipcode": getattr(store, "zipcode", "") or "", "city": getattr(store, "city", "") or ""}, zips, cities)

    def keep(parse, key) -> bool:
        try:
            return inside(parse(key))
        except Exception:  # noqa: BLE001 – neprepoznata trgovina: preskoči (izvan regije je češće)
            return False

    def wrap_list(cls, name, parse_of):
        orig = getattr(cls, name)

        def f(self, *a, **k):
            urls = orig(self, *a, **k)
            out = [u for u in urls if keep(parse_of(self), u)]
            log.info(f"{cls.__name__}: {len(out)} od {len(urls)} cjenika u regiji")
            return out

        setattr(cls, name, f)

    def wrap_dict(cls, name, parse_of):
        orig = getattr(cls, name)

        def f(self, *a, **k):
            items = orig(self, *a, **k)
            out = {t: u for t, u in items.items() if keep(parse_of(self), t)}
            log.info(f"{cls.__name__}: {len(out)} od {len(items)} cjenika u regiji")
            return out

        setattr(cls, name, f)

    from crawler.store.dukat import DukatCrawler
    from crawler.store.kaufland import KauflandCrawler
    from crawler.store.konzum import KonzumCrawler
    from crawler.store.ktc import KtcCrawler
    from crawler.store.lidl import LidlCrawler
    from crawler.store.spar import SparCrawler

    wrap_list(KonzumCrawler, "get_index", lambda self: self.parse_store_info)
    wrap_dict(KauflandCrawler, "get_index", lambda self: self.parse_store_info)
    wrap_dict(SparCrawler, "fetch_price_list_index", lambda self: self.parse_store_from_filename)
    wrap_list(DukatCrawler, "parse_index", lambda self: self.parse_store_from_url)
    wrap_list(LidlCrawler, "get_index", lambda self: (lambda url: self.parse_store_from_filename(unquote(basename(url)))))

    # Bipa: cjenik po trgovini, a karta trgovina (enrichment/stores.csv) nema bjelovarske; dopuna iz
    # naziva datoteka na bipa.hr/cjenici (10. 12. 2026.). Preuzimaju se samo trgovine u regiji.
    from crawler.store.bipa import BipaCrawler
    from crawler.store.models import Store

    orig_mapped = BipaCrawler.get_mapped_store

    def bipa_store(self, store_id, name):
        extra = EXTRA_STORES.get("bipa", {}).get(store_id)
        if extra is None:
            return orig_mapped(self, store_id, name)
        street, city, zipcode = extra
        return Store(chain="bipa", store_id=store_id, name=f"Bipa {city}", store_type="prodavaonica", city=city, street_address=street, zipcode=zipcode, items=[])

    BipaCrawler.get_mapped_store = bipa_store
    orig_bipa_urls = BipaCrawler.get_store_urls

    def bipa_urls(self, date):
        urls = orig_bipa_urls(self, date)
        out = {sid: u for sid, u in urls.items() if keep(lambda s: self.get_mapped_store(s, f"Bipa {s}"), sid)}
        log.info(f"BipaCrawler: {len(out)} od {len(urls)} cjenika u regiji")
        return out

    BipaCrawler.get_store_urls = bipa_urls

    # Diskont Stanić: datoteka po trgovini na Google Driveu; preuzimaju se samo trgovine u regiji (adrese iz STORES u stanic.py).
    from crawler.store.stanic import StanicCrawler

    orig_stanic = StanicCrawler._filter_files_for_date

    def stanic_files(self, entries, date):
        files = orig_stanic(self, entries, date)
        out = [f for f in files if keep(lambda sid: self._make_store(sid, f[2]), f[1])]
        log.info(f"StanicCrawler: {len(out)} od {len(files)} cjenika u regiji")
        return out

    StanicCrawler._filter_files_for_date = stanic_files

    # Cjenik po trgovini, popis po šifri (10. 12. 2026.): Zoo City, Pet Centar, INA, Petrol (adresa iz karte
    # trgovina) i Tisak (adresa u nazivu datoteke). Preuzimaju se samo trgovine u regiji.
    def wrap_keyed(cls, name, make):
        orig = getattr(cls, name)

        def f(self, *a, **k):
            items = orig(self, *a, **k)
            out = {code: v for code, v in items.items() if keep(lambda c: make(self, c, items[c]), code)}
            log.info(f"{cls.__name__}: {len(out)} od {len(items)} cjenika u regiji")
            return out

        setattr(cls, name, f)

    from crawler.store.ina import InaCrawler
    from crawler.store.petcentar import PetCentarCrawler
    from crawler.store.petrol import PetrolCrawler
    from crawler.store.tisak import TisakCrawler
    from crawler.store.zoocity import ZooCityCrawler

    mapped = lambda self, code, _v: self.get_mapped_store(code, str(code))  # noqa: E731
    wrap_keyed(ZooCityCrawler, "get_stores", mapped)
    wrap_keyed(PetCentarCrawler, "get_price_lists", mapped)
    wrap_keyed(InaCrawler, "get_files", mapped)
    wrap_keyed(PetrolCrawler, "get_current_files", mapped)
    wrap_keyed(TisakCrawler, "get_store_files", lambda self, code, f: self.make_store(code, f.address))

    # KTC: stranica po poslovnici; adresa je tek u CSV-u, pa se bira po nazivu grada u poveznici.
    orig_ktc = KtcCrawler.parse_index
    names = {fold(c) for c in cities}

    def ktc_index(self):
        urls = orig_ktc(self)
        out = [u for u in urls if any(n in fold(unquote(u)).replace("+", " ") for n in names)]
        log.info(f"KtcCrawler: {len(out)} od {len(urls)} poslovnica u regiji")
        return out or urls

    KtcCrawler.parse_index = ktc_index

    # Plodine (vlasnica 14. 12. 2026.): jedna ZIP datoteka za cijelu Hrvatsku, CSV po trgovini s adresom i
    # poštanskim brojem u nazivu – trgovine izvan regije se preskoče prije čitanja CSV-a.
    from crawler.store.plodine import PlodineCrawler

    orig_select = PlodineCrawler.select_files

    def plodine_select(self, zip_fp, date):
        groups = orig_select(self, zip_fp, date)
        out = {sid: files for sid, files in groups.items() if files and inside(files[0].store)}
        log.info(f"PlodineCrawler: {len(out)} od {len(groups)} trgovina u regiji")
        return out

    PlodineCrawler.select_files = plodine_select

    # Studenac: jedna ZIP datoteka (~1 400 trgovina, 3,4 GB XML-a) bez poštanskog broja; adresa je na početku
    # svake datoteke. Brzo se pročita samo adresa (bez parsiranja proizvoda), a cijela datoteka samo za trgovine
    # u regiji. Sva mjesta se ispišu u log radi provjere popisa mjesta regije.
    import re as _re

    from crawler.store.studenac import StudenacCrawler

    orig_parse_xml = StudenacCrawler.parse_xml
    adr = _re.compile(rb"<Adresa>(.*?)</Adresa>", _re.S)
    seen: dict[str, int] = {}

    def studenac_parse(self, xml_content):
        m = adr.search(xml_content[:4096])
        if m:
            try:
                _street, city = self.parse_address(m.group(1).decode("utf-8", "replace"))
            except Exception:  # noqa: BLE001
                city = ""
            seen[city] = seen.get(city, 0) + 1
            if city and not inside(type("S", (), {"zipcode": "", "city": city})()):
                return None
        return orig_parse_xml(self, xml_content)

    StudenacCrawler.parse_xml = studenac_parse

    import atexit

    def studenac_cities():
        if seen:
            inn = sorted(c for c in seen if c and fold(c) in names)
            out = sorted(c for c in seen if c and fold(c) not in names)
            print(f"Studenac: {sum(seen[c] for c in inn)} trgovina u regiji ({', '.join(inn)}); preskočena mjesta ({len(out)}): {', '.join(out)}", flush=True)

    atexit.register(studenac_cities)


def main() -> int:
    polite_crawling()
    record_publish_times()
    rules = region_rules(dict(os.environ))
    if rules is not None:
        from crawler.store import models

        patch_store(models.Store, *rules)
        only_region_downloads(*rules)
        print(f"Regija {os.environ.get('REGION', 'bjelovar')}: proizvodi trgovina izvan regije se ne čuvaju", flush=True)
    from crawler.cli.crawl import main as crawl_main

    sys.argv = ["crawl", *sys.argv[1:]]
    try:
        return crawl_main() or 0
    finally:
        print_summary()


if __name__ == "__main__":
    sys.exit(main())
