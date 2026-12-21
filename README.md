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
data/befunde/               Befunde aus gedruckten Bibliografien (.json/.jsonl, von capitulum)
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

## Stand

- 67 Entitäten, 224 Aussagen (193 mit Beleg), 41 Quellen. Alles aus einer Web-Recherche vom 21.12.2026, **ungeprüft**.
- *Der grüne Heinrich*: 2 Fassungen, 3 Ausgaben, 2 Übersetzungen, 2 Digitalisate, 1 annotiertes Exemplar (SLA), 1 zeitgenössische Besprechung (Grenzboten 1880), 6 Forschungsbeiträge.
- Sichtbar gemachte Widersprüche: Lizenz des DTA-Digitalisats; Erscheinungsjahr der Spitteler- und der Amiel-Ausgabe.
- Offene Punkte stehen auf den jeweiligen Seiten unter «Offene Punkte».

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

- **Daten** (`data/`, `docs/`): [CC0 1.0](LICENSE-DATA)
- **Code** (`build.py`, `templates/`, `static/`, `schema/`): [MIT](LICENSE)

Verlinkte Digitalisate und Quellen haben eigene Lizenzen.
