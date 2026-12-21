# Bibliochronik – Prototyp

Webseite: https://eliaskreyenbuehl.github.io/bibliochronik/

**Prototyp, Daten unvollständig und ungeprüft.**

Hyperverlinkte HTML-Seiten für Werke, Fassungen, Ausgaben, Digitalisate, Exemplare, Rezeption und Forschung, Personen, Verlage, Orte und Themen (MOCs). Alle Angaben sind **Aussagen mit Belegen**. Ausgearbeitetes Beispiel: Gottfried Keller, *Der grüne Heinrich*, mit beiden Fassungen. Dazu vier weitere Werke um 1880 im selben Modell.

Das Modell ist in **[DATENMODELL.md](DATENMODELL.md)** beschrieben.

## Struktur

```
config.json                 Titel, base_url für GitHub Pages
data/<typ>/<id>.json        eine Entität pro Datei (werke, fassungen, ausgaben, …)
data/quellen.json           alle Belege (Titel, URL, Abrufdatum)
data/befunde/               Befunde aus gedruckten Bibliografien (.jsonl)
data/importe/               übernommene Listen, eine Entität pro Zeile
scripts/                    Import und Überführung der Chronik
schema/eigenschaften.json   Vokabular der Eigenschaften inkl. Wikidata-Entsprechungen
schema/befund.schema.json   Format der Befunde
templates/                  Jinja2-Vorlagen (base, entitaet, liste, index)
build.py                    prüft die Daten und baut alles nach docs/
docs/                       Ergebnis für GitHub Pages
```

## Bauen und ansehen

```powershell
pip install jinja2
python build.py
start docs\index.html
```

`build.py` bricht ab, wenn eine Eigenschaft unbekannt ist, ein Verweis ins Leere geht, ein Zieltyp nicht passt oder ein Beleg in `quellen.json` fehlt.

## Auf GitHub Pages veröffentlichen

1. In `config.json` die `base_url` setzen, z. B. `https://BENUTZERNAME.github.io/bibliochronik/`
2. `python build.py`
3. Repo anlegen und pushen (`git init`, `git add .`, `git commit`, `git remote add origin …`, `git push -u origin main`)
4. GitHub: Settings → Pages → «Deploy from a branch», Branch `main`, Ordner `/docs`

## Stand: Prototyp v3 (21.12.2026)

Die Liste deutschschweizer Erzählliteratur 1880–1930 (Susanne Gubser, UB Basel) wird mit der «Bibliographie und literarischen Chronik der Schweiz» abgeglichen. Alles ist maschinell erarbeitet und **ungeprüft**.

- 297 Personen und 1727 Werke der Liste, mit GND, Lebensdaten, Geschlecht und Region, soweit vorhanden
- 3740 Einträge der Chronik, Jahrgang 1880 vollständig und Jahrgang 1881 bis Spalte 292, mit Link zum Scan. Nicht gelesene Spalten: `data/abdeckung_blcs.json`
- Volltext-Abgleich 1876–1900: 242 Werke der Liste im OCR-Text aller Jahrgänge gesucht (PaddleOCR, Projekt Montes), 73 als Eintrag verzeichnet, 20 nur erwähnt, ungeprüft: `data/abgleich_volltext.json`, Bände und Jahrgänge in `data/baende_blcs.json`, Skript `scripts/volltext_abgleich.py`
- 102 weitere Personen aus dem Basler Literarischen Archiv, bis Geburtsjahr 1910
- Ausgaben aus swisscovery über einen einfachen Titelvergleich
- 218 Verweise auf Digitalisate zu 149 Werken: Bilder (e-rara, Google Books), TEI (ELTeC-gsw), Text (Project Gutenberg). Filterbar in der Werkliste
- 22 Verfasser:innen aus der Chronik, die in der Liste fehlen: `data/kandidaten_blcs.json`

`data/importe/` und `data/befunde/` erzeugen die Skripte in `scripts/`. Die Rohdaten dazu liegen nicht im Repo.

## Nächste Anreicherungen (Agenten-Aufträge)

| Auftrag | Quelle | Ergebnis im Modell |
|---|---|---|
| Sekundärliteratur, bei der das Werk Schlagwort ist | Alma-SRU (Skill `zb-alma-sru`), z. B. `alma.subjects="grüne Heinrich"` | `beitrag` mit `handelt_von`, `methode: katalog` |
| Verfasser:innen der Monografien ohne Autor | SRU/DNB | `autor` am Beitrag |
| e-rara-Link der 3. Auflage 1884, weitere Digitalisate | e-rara OAI/IIIF (Skill `zb-vlm`), DDB, Internet Archive | `digitalisat` mit `url` und IIIF-Manifest |
| Besprechungen 1879–1881 | e-newspaperarchives.ch, Grenzboten, Deutsche Rundschau | `beitrag` mit `bespricht` → Ausgabe |
| Personen- und Werknormdaten | GND, Wikidata, metagrid.ch | `gnd`, `wikidata`, `hls` |
| Befunde | BLCS (capitulum), ZüBi, Personalbibliografien | `data/befunde/` |

## Lizenz

- **Daten** (`data/`, `docs/`): [CC0 1.0](LICENSE-DATA), **ausser** der übernommenen Liste
- **Liste deutschschweizer Erzählliteratur 1880–1930** (in `data/importe/montes.jsonl` und den Seiten daraus): Susanne Gubser, Universitätsbibliothek Basel, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de), bereinigt von Giulia Grisot, hier umgeformt und mit Normdaten ergänzt
- **Code** (`build.py`, `templates/`, `static/`, `schema/`): [MIT](LICENSE)

Verlinkte Digitalisate und Quellen haben eigene Lizenzen.
