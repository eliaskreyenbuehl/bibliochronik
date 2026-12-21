# Datenmodell

## Grundidee

Es gibt keine festen Felder pro Datensatz, sondern **Entitäten mit Aussagen**, wie bei Wikidata/Wikibase. Jede Aussage trägt ihre eigene Herkunft. Damit lässt sich der Bestand später ohne Umbau in eine Wikibase (Limbus) überführen.

```json
{
  "id": "keller-gruene-heinrich-a-goeschen-1879",
  "typ": "ausgabe",
  "label": "Stuttgart: Göschen, 1879–1880 (Neue Ausgabe)",
  "standard": {"methode": "recherche", "konfidenz": 0.9, "geprueft": null, "datum": "2026-12-21"},
  "aussagen": [
    {"eigenschaft": "ausgabe_von", "wert": {"ref": "keller-gruene-heinrich-f2"}, "belege": ["grenzboten-1880"], "konfidenz": 1.0},
    {"eigenschaft": "verlag", "wert": {"ref": "goeschen"}, "belege": ["grenzboten-1880"]},
    {"eigenschaft": "umfang", "wert": "4 Bände", "belege": ["grenzboten-1880"]}
  ],
  "notiz": "optional: offene Punkte"
}
```

- **`standard`** gilt für alle Aussagen, die `methode`, `konfidenz` oder `geprueft` nicht selbst setzen.
- **`wert`** ist Text oder ein Verweis `{"ref": "<id>"}`.
- **`belege`** verweisen auf Einträge in `data/quellen.json` (Titel, URL, Abrufdatum).
- **`qualifikatoren`** unterscheiden gleichartige Aussagen, z. B. `{"band": "2"}`.
- **`methode`**: `recherche` (Agent, Web), `katalog` (SRU/Normdaten), `llm` (aus Text erschlossen), `redaktionell` (bewusste Zuordnung), `manuell`.
- **`geprueft`**: Kürzel der prüfenden Person. Wird nur von Menschen gesetzt.
- Mehrere Aussagen derselben Eigenschaft mit verschiedenen Werten sind erlaubt. Der Generator markiert sie als **Widerspruch**, wenn keine Qualifikatoren sie unterscheiden (Beispiel: zwei Lizenzangaben zum DTA-Digitalisat).

Das Vokabular steht in `schema/eigenschaften.json`: Bezeichnung, Typ, erlaubte Ziele, Bezeichnung der Gegenrichtung und, wo eindeutig, die entsprechende Wikidata-Property.

## Entitätstypen

| Typ | Ordner | Beispiel |
|---|---|---|
| Werk | `werke` | Der grüne Heinrich |
| Fassung (inkl. Übersetzung) | `fassungen` | zweite Fassung 1879/80; dänische Übersetzung |
| Ausgabe | `ausgaben` | Stuttgart: Göschen, 1879–1880 |
| Digitalisat | `digitalisate` | DTA, Bd. 1–4 |
| Exemplar | `exemplare` | SLA, Sammlung Fraenkel, annotiert |
| Beitrag | `beitraege` | Besprechung, Aufsatz, Monografie |
| Person | `personen` | Gottfried Keller, Adolf Stern |
| Verlag | `verlage` | Göschen |
| Ort | `orte` | Stuttgart |
| Periodikum | `periodika` | Die Grenzboten |
| Thema | `themen` | Schweizer Literatur um 1880 |

Die Ebenen Werk → Fassung → Ausgabe → Digitalisat/Exemplar folgen grob dem Bibliotheksmodell IFLA LRM (Werk, Expression, Manifestation, Exemplar).

## Typisierte Beziehungen

| Eigenschaft | von → nach | Gegenrichtung auf der Zielseite |
|---|---|---|
| `fassung_von` | Fassung → Werk | Fassungen |
| `bearbeitung_von` | Fassung → Fassung | Bearbeitet in |
| `uebersetzung_von` | Fassung → Fassung/Werk | Übersetzungen |
| `ausgabe_von` | Ausgabe → Fassung | Ausgaben |
| `digitalisat_von` | Digitalisat → Ausgabe | Digitalisate |
| `exemplar_von` | Exemplar → Ausgabe | Exemplare |
| `autor` | Werk/Beitrag → Person | Verfasst |
| `verlag`, `erscheinungsort`, `erschienen_in` | Ausgabe/Beitrag → Verlag/Ort/Periodikum | Verlegte Ausgaben, Hier erschienen, Darin erschienen |
| `bespricht` | Beitrag → beliebig | Besprochen in |
| `handelt_von` | Beitrag → beliebig | Literatur darüber |
| `erwaehnt` | Beitrag → beliebig | Erwähnt in |
| `thema` | beliebig → Thema | Zugeordnet |

Beziehungen werden nur in einer Richtung gespeichert, die Gegenrichtung berechnet der Generator. Eine Aussage kann auf der genauesten Ebene ansetzen: Die Grenzboten-Besprechung bespricht die **Ausgabe** 1879/80, die Groddeck-Studie handelt vom **Werk**, die Studie «Roman aus Diskursen» von der **ersten Fassung**, «anonym erschienen» ist ein Merkmal der **Ausgabe**. Die Werkseite sammelt alles darunter ein.

## Was die Seiten daraus machen

- **Werkseite:** Baum aus Fassungen, Ausgaben, Digitalisaten und Exemplaren; zeitgenössische Rezeption (bis 1914) und Forschung, jeweils mit der getroffenen Ebene; Befunde; Themen; Belege als Fussnoten.
- **Jede andere Entität:** Einordnung (Werk › Fassung › Ausgabe), alle Aussagen mit Belegen und Status, «Verweise auf diese Seite». Verlags-, Orts- und Periodikumsseiten werden so automatisch zu kleinen MOCs.
- **JSON-LD** je Typ (CreativeWork, Book, Review, ScholarlyArticle, Person, Organization, Place, Periodical, CollectionPage) mit `sameAs` auf GND, Wikidata, HLS, VIAF.

## Regeln für Agenten

1. Keine Aussage ohne Beleg, ausser `methode: redaktionell`.
2. Lieber eine Aussage mit tiefer Konfidenz und Notiz als keine. Unsicheres wird auf der Seite markiert.
3. Nie `geprueft` setzen.
4. Neue Quellen zuerst in `quellen.json` eintragen.
5. Bei Widerspruch beide Aussagen behalten, nicht entscheiden.
6. `python build.py` muss ohne Fehler durchlaufen; er prüft Verweise, Zieltypen und Belege.
