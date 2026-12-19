# Bjelovar danas – preuzimanje cjenika

Javni repozitorij samo za dnevno preuzimanje cjenika trgovina u Bjelovarsko-bilogorskoj županiji (zakon o cjenicima, javni podaci trgovina).
Uvoz u bazu i sve ostalo projekta [Bjelovar danas](https://bjelovardanas.app) nalaze se u zasebnom, privatnom repozitoriju.

- `scripts/prices/cijene-api` – izvorni crawler [senko/cijene-api](https://github.com/senko/cijene-api) (AGPL-3, git subtree) s dvije lokalne ispravke (Bipa, Plodine).
- `scripts/prices/regional_crawl.py`, `filter_region.py` – preuzimanje samo trgovina u regiji.
- `.github/workflows/crawl.yml` – dnevno preuzimanje (pokreće ga Worker projekta), objavljuje izdanje `cjenici-DAN-ID` (`cjenici.tar.gz`).
- `.github/workflows/nadzor.yml` – svako jutro preuzima novu verziju izvornog crawlera i objavljuje je samo ako prođu testovi.

Izdanja se brišu nakon 7 dana. Ovdje nema tajni; `GOOGLE_API_KEY` i token za pokretanje uvoza su GitHub tajne.
