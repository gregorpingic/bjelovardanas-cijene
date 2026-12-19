import datetime
import io
import logging
from zipfile import ZipFile

from crawler.store.plodine import PlodineCrawler


def test_cafe_files_are_skipped_without_warning(caplog):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("KAFIC_VIS__KAFIC_VIS_K162_30_17122026033225.csv", "x")
        z.writestr(
            "SUPERMARKET_PAKRACKA_ULICA_7_43000_BJELOVAR_026_581_17122026032900.csv",
            "x",
        )

    with caplog.at_level(logging.WARNING):
        groups = PlodineCrawler().select_files(
            ZipFile(buf), datetime.date(2026, 12, 17)
        )

    assert list(groups) == ["026"]
    assert "Failed to match" not in caplog.text
