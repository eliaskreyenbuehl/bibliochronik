"""Überführt die Haiku-Extraktion der BLCS (Jg. X und XI, 1880–1881) in das Befund-Schema.

Eingabe:  rohdaten/blcs/chronik_eintraege_haiku.jsonl (unverändert)
          rohdaten/blcs/<band>_djvu.xml (Text mit Koordinaten, Internet Archive)
Ausgabe:  data/befunde/blcs-<jahrgang>.jsonl, eine Datei je Jahrgang
Bisher liegt aus dem Doppelband XI/XII nur Jg. 1881 (Blatt 6–150, mit Lücken) vor. Jg. 1882 (ab Blatt 169) braucht eine eigene Zeile in BAENDE.
Der Band zählt gedruckte Spalten, zwei je Blatt. `quelle.seite` und `quelle.spalte` tragen die Spaltenzahl.
Zuordnung: am Scan geprüft (ZUORDNUNG), Funde aus data/kandidaten_blcs.json, sonst per Regel
(Nachname und erster Vorname gleich, Geburtsjahr bis 1862; Titelanfang gleich -> Werk).
          data/abdeckung_blcs.json, nicht gelesene Spalten je Jahrgang (aus chronik_blaetter_status.csv)
Aufruf:   python scripts/blcs_zu_befunden.py
"""
import collections
import concurrent.futures
import csv
import difflib
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parent.parent
ROH = ROOT / "rohdaten" / "blcs"
# Band -> Jahrgang, Bandnummer, letztes Blatt dieses Jahrgangs in den Daten
BAENDE = {"bibliographieund10unse": (1880, "10", 188), "bibliographieund1112unse": (1881, "11", 168)}
DATUM = "2026-12-21"

# Alle in Jg. 1880. Am Scan geprüfte Zuordnungen: (blatt, block) -> match, dazu allfällige Korrekturen an der Quelle
ZUORDNUNG = {
    (55, 25): {"ziel": "meyer-heilige-a-haessel-1880", "konfidenz": 0.95, "kandidat_neu": False,
               "personen": ["meyer-conrad-ferdinand"],
               "begruendung": "Autor, Titel, Untertitel, Ort und Verlag stimmen; der Eintrag nennt 1. und 2. Auflage zusammen, das Jahr fehlt."},
    (112, 26): {"ziel": "spyri-im-rhonetal", "konfidenz": 0.95, "kandidat_neu": False, "personen": ["spyri-johanna"],
                "begruendung": "Autorin und Titel stimmen (Schreibweise Rhonethal), Jahr 1880 passt. Rubrik der Extraktion (Schulprogramme) war falsch mitgeführt und ist entfernt."},
    (21, 11): {"ziel": None, "konfidenz": 0.9, "kandidat_neu": True, "personen": ["amiel-henri-frederic"],
               "begruendung": "Anderes Werk derselben Person, als «Amiel, Frédéric» verzeichnet, noch nicht in data/werke."},
}
RUBRIK_FALSCH = {(112, 26)}
# Jg. 1880, Blatt 142–145: Die Extraktion führt «Statistisches» von einer verwechselten Seite mit.
# Die Rubrik beginnt laut OCR-Text auf Blatt 141 (Heft 10, «I. Bibliographie»).
RUBRIK_HEFT10 = "I. Bibliographie. Neue Erscheinungen der Schweiz und über die Schweiz. Nouvelles Publications de la Suisse et sur la Suisse."
# Im Status «gelesen», die Titel des Blatts fehlen aber in der Extraktion
OHNE_EINTRAEGE = {("bibliographieund10unse", 141)}
# Zuordnung über Spalte und Textanfang: (jahrgang, spalte, textanfang) -> match
ZUORDNUNG_TEXT = {
    (1881, 44, "Tandem, Carl Felix"): {"ziel": "spitteler-prometheus-a-sauerlaender-1880", "konfidenz": 0.95, "kandidat_neu": False,
        "personen": ["spitteler-carl"], "begruendung": "Pseudonym Carl Felix Tandem, Titel, Ort und Verlag stimmen. Verzeichnet ist der erste Teil."},
    (1881, 255, "Tandem, Carl Felix"): {"ziel": "spitteler-prometheus", "konfidenz": 0.95, "kandidat_neu": False,
        "personen": ["spitteler-carl"], "begruendung": "Pseudonym Carl Felix Tandem, Titel und Verlag stimmen. Verzeichnet sind der zweite Teil und die Gesamtausgabe."},
    (1881, 104, "Volksschriften, Berner"): {"ziel": "mueller-jakob-der-kraemer-oder-wie", "konfidenz": 0.85, "kandidat_neu": False,
        "personen": ["mueller-ernst"], "begruendung": "Titel und Name stimmen. Die Liste nennt 1882, der Eintrag steht im Jahrgang 1881."},
    (1881, 122, "Auf verschlungenen Wegen"): {"ziel": "schwerzenbach-auf-verschlungenen-wegen-oder-alles", "konfidenz": 0.85, "kandidat_neu": False,
        "personen": ["schwerzenbach-bertha-von"], "begruendung": "Titel und Jahr stimmen, Verfasserangabe nur als «B. v. Sch.»."},
}


def norm(t):
    return re.sub(r"[\W_]+", "", (t or "").lower())


def lade_zeilen(band):
    """Blatt -> Liste (Text, x0, y0, x1, y1). DjVu-Koordinaten: links, unten, rechts, oben."""
    blaetter = {}
    for o in ET.parse(ROH / f"{band}_djvu.xml").getroot().iter("OBJECT"):
        nr = int(re.search(r"_(\d{4})\.djvu", o.find("PARAM[@name='PAGE']").get("value")).group(1))
        zeilen = []
        for l in o.iter("LINE"):
            w = [(x.text or "", [int(c) for c in x.get("coords").split(",")[:4]]) for x in l.iter("WORD")]
            if w:
                zeilen.append((norm("".join(t for t, _ in w)), min(c[0] for _, c in w), min(c[3] for _, c in w),
                               max(c[2] for _, c in w), max(c[1] for _, c in w)))
        blaetter[nr] = zeilen
    return blaetter


def verorte(eintrag, zeilen):
    """Findet den Eintrag im Text des Blatts. Gibt (Spalte 0/1, Region) oder None."""
    text = norm("".join(eintrag["zeilen"]))
    kopf = text[:32]
    if len(kopf) < 8:
        return None
    best = (0, None)
    for i in range(len(zeilen)):
        kand = "".join(z[0] for z in zeilen[i:i + 3])[:len(kopf)]
        s = difflib.SequenceMatcher(None, kopf, kand, autojunk=False)
        if s.real_quick_ratio() > best[0] and s.quick_ratio() > best[0]:
            q = s.ratio()
            if q > best[0]:
                best = (q, i)
    if best[0] < 0.8:
        return None
    i = best[1]
    spalte = int(zeilen[i][1] > 1400)
    treffer, laenge = [], 0
    for z in zeilen[i:]:
        if laenge >= len(text) * 0.97 or int(z[1] > 1400) != spalte:
            break
        treffer.append(z)
        laenge += len(z[0])
    x0, y0 = min(z[1] for z in treffer) - 20, min(z[2] for z in treffer) - 15
    x1, y1 = max(z[3] for z in treffer) + 20, max(z[4] for z in treffer) + 15
    return spalte, f"{max(x0, 0)},{max(y0, 0)},{x1 - x0},{y1 - y0}"


def typ(e):
    r, k = e["rubrik"], e["kolumnentitel"] or ""
    if re.search(r"CATALOGUE|Belles-Lettres|Beaux-Arts, Grav", r) or "ANZEIGEN" in k:
        return "anzeige"
    if "Referate" in r or "Recensionen" in r:
        return "rezension"
    if re.search(r"Neue Erscheinungen|Nouvelles Publications|Neujahrsbl|Sechsel|Schulprogramme|Brochures parues|^(I\. )?Bibliographie", r) or "BIBLIOGRAPHIE" in k:
        m = re.match(r"\s*(\d+)", e["auflage"] or "")
        return "neuauflage" if m and 2 <= int(m.group(1)) < 100 else "neuerscheinung"
    return "chronik-notiz" if "CHRONIK" in k else "sonstiges"


def worte(t):
    t = "".join(c for c in unicodedata.normalize("NFKD", (t or "").lower()) if not unicodedata.combining(c))
    return re.findall(r"[a-z]+", t)


def regel_abgleich(alle):
    """Ordnet Einträge Personen und Werken aus dem Import zu."""
    kand = collections.defaultdict(list)
    for c in json.loads((ROOT / "data/kandidaten_blcs.json").read_text(encoding="utf-8")):
        for i in c["befunde"]:
            kand[i].append(c)
    offen = set(ZUORDNUNG_TEXT)
    for b in alle:
        for (jg, sp, text), m in ZUORDNUNG_TEXT.items():
            if (b["quelle"]["jahrgang"], b["quelle"]["seite"]) == (jg, sp) and b["eintrag_text"].startswith(text):
                b["match"] = {**m, "relation": "nachweis", "methode": "llm"}
                offen.discard((jg, sp, text))
    if offen:
        sys.exit(f"Zuordnung nicht gefunden: {offen}")
    ent = [json.loads(z) for z in (ROOT / "data/importe/montes.jsonl").read_text(encoding="utf-8").splitlines()]
    werke = collections.defaultdict(list)
    for e in ent:
        if e["typ"] == "werk":
            for a in e["aussagen"]:
                if a["eigenschaft"] == "autor":
                    werke[a["wert"]["ref"]].append(e)
    personen = collections.defaultdict(list)
    for e in ent:
        if e["typ"] == "person" and e["id"] not in {c["id"] for cs in kand.values() for c in cs}:
            jahre = [re.match(r"\d{4}", a["wert"]) for a in e["aussagen"] if a["eigenschaft"] == "lebensdaten"]
            geb = min((int(m.group()) for m in jahre if m), default=0)
            w = worte(e["label"])
            if (geb and geb <= 1862 or e.get("ergaenzung")) and len(w) > 1:
                personen[(w[0], w[-1])].append(e)
    gefunden = set()
    for b in alle:
        if b["id"] in kand:
            cs = kand[b["id"]]
            gefunden.add(b["id"])
            b["match"] = {"ziel": None, "personen": [c["id"] for c in cs], "relation": "nachweis", "methode": "llm",
                          "konfidenz": min(c["konfidenz"] for c in cs),
                          "begruendung": "Erzählprosa ausserhalb der Liste von 2021. " + " ".join(c["notiz"] for c in cs), "kandidat_neu": True}
            continue
        autor = b["normalisiert"]["autor_wie_gedruckt"] or ""
        if b["match"]["personen"] or "," not in autor:
            continue
        nach, vor = autor.split(",", 1)
        nach, vor = worte(nach), worte(vor)
        treffer = personen.get((vor[0], nach[-1]), []) if vor and nach else []
        if len(treffer) != 1:
            continue
        p, t = treffer[0], worte(b["normalisiert"]["titel"])
        ziel = [w["id"] for w in werke[p["id"]] if (x := worte(re.split(r"[.,:;]", w["label"])[0])) and t[:len(x)] == x]
        b["match"] = {"ziel": ziel[0] if len(ziel) == 1 else None, "personen": [p["id"]], "relation": "nachweis", "methode": "regel",
                      "konfidenz": 0.85 if len(ziel) == 1 else 0.6, "kandidat_neu": len(ziel) != 1,
                      "begruendung": "Name stimmt überein" + (", Titelanfang auch." if len(ziel) == 1 else ", Identität nicht geprüft.")}
    if gefunden != set(kand):
        sys.exit(f"Kandidaten-Befunde fehlen: {set(kand) - gefunden}")


def main():
    eintraege, defekt = [], []
    for nr, z in enumerate((ROH / "chronik_eintraege_haiku.jsonl").read_text(encoding="utf-8").split("\n"), 1):
        if z.strip():
            try:
                eintraege.append(json.loads(z))
            except json.JSONDecodeError:
                defekt.append(nr)
    seiten = {b: lade_zeilen(b) for b in BAENDE}
    pruefer = jsonschema.Draft202012Validator(json.loads((ROOT / "schema/befund.schema.json").read_text(encoding="utf-8")))
    zaehler, stat, letzte, alle = collections.Counter(), collections.Counter(), {}, []
    with concurrent.futures.ProcessPoolExecutor(6) as pool:
        orte = list(pool.map(verorte, eintraege, [seiten[e["band"]][e["blatt"]] for e in eintraege], chunksize=60))
    for e, ort in zip(eintraege, orte):
        band, blatt = e["band"], e["blatt"]
        if band == "bibliographieund10unse" and 142 <= blatt <= 145 and "Statistisches" in (e["rubrik"] or ""):
            e["rubrik"] = RUBRIK_HEFT10
            stat["Rubrik Heft 10 korrigiert"] += 1
        jg, bandnr, letztes = BAENDE[band]
        if blatt > letztes:
            sys.exit(f"{band}, Blatt {blatt}: Jahrgang nicht zugeordnet, BAENDE ergänzen")
        key = (blatt, e["block"]) if jg == 1880 else None
        links = 2 * blatt - 9
        kopf = re.match(r"(\d+)\b.*\b(\d+)$", e["kolumnentitel"] or "")
        if kopf and [int(g) for g in kopf.groups()] != [links, links + 1]:
            sys.exit(f"Spaltenzählung passt nicht: {key} {e['kolumnentitel']}")
        if ort:
            letzte[band, blatt] = ort[0]
        else:
            stat["ohne Koordinaten"] += 1
        spalte = links + (ort[0] if ort else letzte.get((band, blatt), 0))
        zaehler[jg, spalte] += 1
        jahr = str(e["jahr"] or "")
        if jahr and not re.fullmatch(r"\d{4}", jahr):
            stat["Jahr nicht einfach"] += 1
        text = norm("".join(e["zeilen"]))
        for feld in ("titel", "ort", "verlag"):
            if e[feld] and norm(e[feld]) not in text:
                stat[f"{feld} nicht wörtlich im Eintrag"] += 1
        bild = f"https://iiif.archive.org/image/iiif/3/{band}%2F{band}_jp2.zip%2F{band}_jp2%2F{band}_{blatt:04d}.jp2"
        m = ZUORDNUNG.get(key)
        b = {
            "id": f"blcs-{jg}-s{spalte:03d}-{zaehler[jg, spalte]:02d}",
            "quelle": {"kuerzel": "blcs", "titel": "Bibliographie und literarische Chronik der Schweiz",
                       "jahrgang": jg, "band": bandnr, "heft": None, "seite": spalte, "seite_scan": blatt,
                       "spalte": str(spalte) if ort else f"{spalte}?", "eintrag_nr": None,
                       "rubrik": None if key in RUBRIK_FALSCH else e["rubrik"],
                       "bild_url": f"{bild}/full/max/0/default.jpg",
                       "iiif_region": f"{bild}/{ort[1]}/max/0/default.jpg" if ort else None},
            "eintrag_text": "\n".join(e["zeilen"]), "eintrag_text_korrigiert": None,
            "typ": typ(e), "sprache": e["sprache"],
            "normalisiert": {"autor_wie_gedruckt": e["verfasser"], "titel": e["titel"], "untertitel": e["zusatz"],
                             "ort": e["ort"], "verlag": e["verlag"],
                             "jahr": int(jahr) if re.fullmatch(r"\d{4}", jahr) else None,
                             "umfang": e["umfang"], "format": e["format"], "preis": e["preis"],
                             # Im Schema noch nicht vorgesehen, hier erhalten:
                             "auflage": e["auflage"], "beteiligte": e["beteiligte"],
                             "enthalten_in": e["enthalten_in"], "jahr_wie_extrahiert": jahr or None},
            "match": {**m, "relation": "nachweis", "methode": "llm"} if m else
                     {"ziel": None, "personen": [], "relation": None, "methode": "regel", "konfidenz": 0,
                      "begruendung": "Noch nicht abgeglichen.", "kandidat_neu": False},
            "provenienz": {"erstellt_von": "Haiku (Extraktion), blcs_zu_befunden.py (Überführung)", "datum": DATUM,
                           "ocr_engine": None, "geprueft": None},
        }
        for f in pruefer.iter_errors(b):
            sys.exit(f"{b['id']}: {f.message}")
        stat["Typ " + b["typ"]] += 1
        alle.append(b)
    ids = [b["id"] for b in alle]
    assert len(ids) == len(set(ids)), "doppelte IDs"
    regel_abgleich(alle)
    treffer = [b for b in alle if b["match"]["personen"]]
    for b in treffer:
        print(" ", b["id"], b["match"]["methode"], b["match"]["personen"], b["match"]["ziel"], "|", b["eintrag_text"][:90].replace("\n", " "))
    for jg, *_ in BAENDE.values():
        liste = [b for b in alle if b["quelle"]["jahrgang"] == jg]
        (ROOT / f"data/befunde/blcs-{jg}.jsonl").write_text(
            "".join(json.dumps(b, ensure_ascii=False) + "\n" for b in liste), encoding="utf-8", newline="\n")
        print(jg, len(liste), "Einträge")
    with open(ROH / "chronik_blaetter_status.csv", encoding="utf-8-sig") as f:
        status = [(r["band"], int(r["blatt"]), r["status"]) for r in csv.DictReader(f)]
    abdeckung = {}
    for band, (jg, _, letztes) in BAENDE.items():
        fehlt = [b for bd, b, st in status if bd == band and b <= letztes and (st != "gelesen" or (bd, b) in OHNE_EINTRAEGE)]
        bereiche = []
        for b in sorted(fehlt):
            if bereiche and bereiche[-1][1] == 2 * b - 10:
                bereiche[-1][1] = 2 * b - 8
            else:
                bereiche.append([2 * b - 9, 2 * b - 8])
        abdeckung[jg] = {"blaetter": letztes, "nicht_gelesen": len(fehlt), "spalten": [f"{a}–{z}" for a, z in bereiche]}
    (ROOT / "data/abdeckung_blcs.json").write_text(json.dumps(abdeckung, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"{len(alle)} Befunde, {len(treffer)} zugeordnet, defekte Zeilen: {defekt}")
    for k, v in sorted(stat.items()):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
