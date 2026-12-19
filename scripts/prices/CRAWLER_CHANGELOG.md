# Verzije izvornog crawlera (senko/cijene-api)

Novije gore. Upisuje ih nadzor (.github/workflows/cijene-nadzor.yml); povratak: Actions → „Cijene – nadzor” → Run workflow → povratak.

## 2026-12-13 – LOKALNA IZMJENA na 5f035a1 (Bjelovar danas)
- Bipa: novi format CSV-a od 13. 12. 2026. (englesko zaglavlje počinje s „article_name;”, `base_price` umjesto `anchor_price`); crawler/store/bipa.py + tests/crawler/test_bipa_format_20261213.py. Izvorni projekt to još nije popravio; kad popravi, sljedeće preuzimanje može javiti sukob (prijava) – tada prednost ima izvorna verzija.

## 2026-12-12 – 5f035a1 (testovi: prošli)
- prvo preuzimanje u Bjelovar danas kao git subtree (scripts/prices/cijene-api); uključuje popravak Spara (nazivi datoteka s OIB-om)
