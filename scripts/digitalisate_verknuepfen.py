"""Verknüpft Werke der Liste mit frei zugänglichen Digitalisaten: Bild (IMG), TEI-XML (TEI), Nur-Text (TXT).

Eingabe:  rohdaten/montes/katalog_titel.csv (Links im Katalog -> IMG)
          rohdaten/digitalisate/eltec_gsw.csv (Kopfdaten des Korpus ELTeC-gsw -> TEI)
          rohdaten/digitalisate/gutenberg_de.csv (Katalog von Project Gutenberg, deutsch -> TXT)
          data/importe/montes.jsonl
Ausgabe:  data/importe/zz_digitalisate.jsonl (wird nach montes.jsonl geladen)
Inhaltsverzeichnisse und Umschläge im Katalog (toc, tox, d-nb.info/…/04) sind keine Digitalisate und bleiben weg.
Aufruf:   python scripts/digitalisate_verknuepfen.py, nach montes_importieren.py
"""
import collections
import csv
import json
import re

from montes_importieren import DATUM, ROOT, auss, slug, titelkern

ANBIETER = [(r"e-rara", "e-rara.ch"), (r"e-manuscripta", "e-manuscripta.ch"), (r"urn\.ub\.unibe\.ch/.*:google$", "Google Books"),
            (r"pi\.lib\.uchicago\.edu", "University of Chicago Library")]
# Am 21.12.2026 ohne erkennbare Vollansicht bei Google Books, nicht als Digitalisat gezählt
OHNE_VOLLANSICHT = [
    "https://urn.ub.unibe.ch/urn:ch:slsp:ZBZ-00130941:full:google",
    "https://urn.ub.unibe.ch/urn:ch:slsp:ZBZ-00130950:full:google",
    "https://urn.ub.unibe.ch/urn:ch:slsp:ZBZ-00130954:full:google"
]
# Titel, die die Regel nicht findet, von Hand zugeordnet: Datei oder Nummer -> Werk
VON_HAND = {"7500": "spyri-heidi-1", "7511": "spyri-heidi-1",
            "level0/GSW0018_spitteler_kolderi_1922.xml": "spitteler-friedli-der-kolderi"}


def lies(pfad):
    with open(ROOT / "rohdaten" / pfad, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main():
    ent = {}
    for f in (ROOT / "data").glob("*/*.json"):
        e = json.loads(f.read_text(encoding="utf-8"))
        ent[e["id"]] = e
    for z in (ROOT / "data/importe/montes.jsonl").read_text(encoding="utf-8").splitlines():
        e = json.loads(z)
        if e.get("ergaenzung"):
            ent[e["id"]]["aussagen"] += e["aussagen"]
        else:
            ent[e["id"]] = e
    wert = lambda e, k: next((a["wert"] for a in e["aussagen"] if a["eigenschaft"] == k), None)
    out, stat, offen = [], collections.Counter(), []

    def neu(i, label, ziel, fmt, anbieter, url, quelle, konf, methode="regel", notiz=None):
        e = {"id": i, "typ": "digitalisat", "label": label, "import": "digitalisate",
             "standard": {"methode": methode, "konfidenz": konf, "geprueft": None, "datum": DATUM},
             "aussagen": [auss("digitalisat_von", {"ref": ziel}, [quelle], methode, konf), auss("format", fmt, [quelle], methode, 0.9),
                          auss("anbieter", anbieter, [quelle], methode, 0.9), auss("url", url, [quelle], "katalog", 0.9)]}
        if notiz:
            e["notiz"] = notiz
        out.append(e)
        stat[f"{fmt} {anbieter}"] += 1

    # IMG: Links in den Katalogsätzen der Ausgaben
    links = {r["mms_id"]: re.findall(r"https?://[^\s;]+", r["urls"]) for r in lies("montes/katalog_titel.csv") if r["urls"]}
    for e in list(ent.values()):
        if e["typ"] != "ausgabe" or e.get("import") != "montes":
            continue
        urls = {}
        for a in e["aussagen"]:
            m = re.search(r"alma(\d+)$", str(a["wert"])) if a["eigenschaft"] == "url" else None
            for u in links.get(m.group(1), []) if m else []:
                anb = next((n for p, n in ANBIETER if re.search(p, u)), None)
                if anb and u not in OHNE_VOLLANSICHT:
                    u = re.sub(r"^https?://(dx\.)?doi\.org/", "https://doi.org/", u)
                    u = re.sub(r"e-rara(\d)", r"e-rara-\1", u)  # Tippfehler im Katalog
                    urls.setdefault(u, anb)
        for nr, (u, anb) in enumerate(urls.items(), 1):
            neu(f"{e['id']}-dig-{nr}", f"{anb}: {e['label']}", e["id"], "IMG", anb, u, "swisscovery", 0.8)

    # Werke je Person, Personen über Wikidata oder Nachname und erster Vorname
    werke, name, qid = collections.defaultdict(list), collections.defaultdict(set), {}
    for e in ent.values():
        if e["typ"] == "werk" and wert(e, "autor"):
            werke[wert(e, "autor")["ref"]].append(e)
    for e in ent.values():
        if e["typ"] == "person" and e["id"] in werke:
            for a in e["aussagen"]:
                if a["eigenschaft"] == "wikidata":
                    qid[a["wert"]] = e["id"]
                if a["eigenschaft"] == "namensform" and "," in a["wert"]:
                    n, v = a["wert"].split(",")[:2]
                    name[slug(n).split("-")[0], (slug(v).split("-") or [""])[0]].add(e["id"])
            w = slug(e["label"]).split("-")
            name[w[-1], w[0]].add(e["id"])

    def person(q, autor):
        if q in qid:
            return qid[q]
        n, _, v = re.sub(r"\(.*|\d.*", "", autor).partition(",")
        n = slug(re.sub(r"^von ", "", n)).split("-")
        t = name.get((n[-1], slug(v).split("-")[0]), set()) if n and v.strip() else set()
        return next(iter(t)) if len(t) == 1 else None

    def werk(p, titel, j=None):
        """Titelanfang gleich. Kurze Titel müssen ganz übereinstimmen, bei mehreren Treffern entscheidet das Jahr."""
        t = [x.replace("th", "t") for x in titelkern(titel)]
        tr = []
        for w in werke[p]:
            k = [x.replace("th", "t") for x in titelkern(w["label"])]
            if k == t or min(len(k), len(t)) >= 3 and (t[:len(k)] == k or k[:len(t)] == t):
                tr.append(w)
        if len(tr) > 1:
            tr = [w for w in tr if titelkern(w["label"]) == titelkern(titel)] or tr
        if len(tr) > 1 and j:
            tr = [w for w in tr if wert(w, "jahr") == j] or tr
        return tr[0]["id"] if len({w["id"] for w in tr}) == 1 else None

    for r in lies("digitalisate/eltec_gsw.csv"):
        p = person(r["wikidata"], r["autor"])
        w = VON_HAND.get(r["datei"]) or (werk(p, r["titel"], r["jahr"]) if p else None)
        if not w:
            offen.append(("TEI", r["datei"].split("/")[-1], r["autor"], r["titel"], r["jahr"], p))
            continue
        nr = re.search(r"GSW\d+", r["datei"]).group().lower()
        neu(f"{w}-dig-{nr}", f"ELTeC-gsw: {r['titel']} ({r['jahr']})", w, "TEI", "ELTeC-gsw",
            "https://github.com/COST-ELTeC/ELTeC-gsw/blob/master/" + r["datei"], "eltec-gsw", 0.9,
            notiz="Im Korpus als unvollständig bezeichnet." if "incomplete" in r["datei"] else None)
    for r in lies("digitalisate/gutenberg_de.csv"):
        for a in r["autoren"].split("; "):
            p = person(None, a) if "[" not in a and "," in a else None
            if not p:
                continue
            titel = r["titel"].split("\n")[0]
            w = VON_HAND.get(r["nr"]) or werk(p, titel)
            if not w:
                offen.append(("TXT", r["nr"], a, titel, "", p))
                continue
            neu(f"{w}-dig-pg{r['nr']}", f"Project Gutenberg: {titel}", w, "TXT", "Project Gutenberg",
                f"https://www.gutenberg.org/ebooks/{r['nr']}", "gutenberg", 0.85)
    ids = [e["id"] for e in out]
    assert len(ids) == len(set(ids)), "doppelte IDs"
    (ROOT / "data/importe/zz_digitalisate.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in out), encoding="utf-8", newline="\n")
    print(len(out), "Digitalisate", dict(stat))
    print("nicht zugeordnet:")
    for o in offen:
        print("  ", *o)


if __name__ == "__main__":
    main()
