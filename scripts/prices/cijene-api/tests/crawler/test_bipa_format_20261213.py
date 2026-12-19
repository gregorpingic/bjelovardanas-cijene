"""Bipa: CSV format from 2026-12-13 (header "article_name;…", base_price instead of anchor_price). Local fix in bjelovardanas."""

from crawler.store.bipa import BipaCrawler

CSV = (
    "Naziv;Sifra;Marka;Neto_Kolicina;Jedinica_mjere;Maloprodajna_cijena;Posebni_oblik_prodaje;"
    "Cijena_za_jedinicu_mjere;Barkod_artikla;EAN_barkod;Bazna_cijena\n"
    "article_name;code;brand;net_quantity;unit_of_measure;retail_price;promo_active;price_per_uom;barcode;ean_barcode;base_price\n"
    "DUREX EXTRA SAFE 3 KOM;100628;DUREX;3;ST;4,10;NE;1,37;5010232968028;;4,10\n"
    "ELSEVE SAMPON COLOR VIVE 250ML;101809;ELSEVE;250;ML;4,20;DA;16,80;3600523327713;;4,55\n"
)


def test_new_format_is_read():
    products = BipaCrawler().parse_csv(CSV, delimiter=";")
    by_code = {p.product_id: p for p in products}
    assert set(by_code) == {"100628", "101809"}
    sale = by_code["101809"]
    assert str(sale.price) == "4.20"
    assert str(sale.special_price) == "4.20"
    assert str(sale.anchor_price) == "4.55"
    assert sale.barcode == "3600523327713"
    assert by_code["100628"].special_price is None
