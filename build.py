"""Baut statische, hyperverlinkte HTML-Seiten aus data/ nach docs/ (für GitHub Pages).

Datenmodell: Entitäten (Werk, Fassung, Ausgabe, Digitalisat, Exemplar, Beitrag, Person,
Verlag, Ort, Periodikum, Thema) mit Aussagen. Jede Aussage hat Eigenschaft, Wert,
Belege (Quellen-IDs), Methode, Konfidenz und Prüfstatus. Beziehungen sind Aussagen mit
{"ref": "<id>"} als Wert; die Gegenrichtung wird beim Bauen berechnet.

Aufruf:  python build.py
Voraussetzung: Python 3.9+, Jinja2 (pip install jinja2)
"""
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).parent
DATA = ROOT / "data"
OUT = ROOT / "docs"

TYPEN = {  # typ: (Ordner, Bezeichnung Singular, Plural)
    "werk": ("werke", "Werk", "Werke"),
    "fassung": ("fassungen", "Fassung", "Fassungen"),
    "ausgabe": ("ausgaben", "Ausgabe", "Ausgaben"),
    "digitalisat": ("digitalisate", "Digitalisat", "Digitalisate"),
    "exemplar": ("exemplare", "Exemplar", "Exemplare"),
    "beitrag": ("beitraege", "Beitrag", "Beiträge"),
    "person": ("personen", "Person", "Personen"),
    "verlag": ("verlage", "Verlag", "Verlage"),
    "ort": ("orte", "Ort", "Orte"),
    "periodikum": ("periodika", "Periodikum", "Periodika"),
    "thema": ("themen", "Thema", "Themen"),
}
# Kanten, über die ein Knoten zu seinem Werk "hinaufsteigt"
AUFWAERTS = ["fassung_von", "uebersetzung_von", "ausgabe_von", "digitalisat_von", "exemplar_von"]
SPRACHEN = {"de": "Deutsch", "fr": "Französisch", "it": "Italienisch", "rm": "Rätoromanisch",
            "da": "Dänisch", "fi": "Finnisch", "en": "Englisch"}


class Daten:
    def __init__(self):
        self.eig = json.loads((ROOT / "schema" / "eigenschaften.json").read_text(encoding="utf-8"))
        self.eig.pop("_hinweis", None)
        self.quellen = json.loads((DATA / "quellen.json").read_text(encoding="utf-8"))
        self.ent = {}
        for typ, (ordner, *_ ) in TYPEN.items():
            for f in sorted((DATA / ordner).glob("*.json")):
                e = json.loads(f.read_text(encoding="utf-8"))
                if e["id"] != f.stem or e["typ"] != typ:
                    sys.exit(f"Fehler: {f}: id/typ passt nicht zu Dateiname/Ordner")
                if e["id"] in self.ent:
                    sys.exit(f"Fehler: ID doppelt: {e['id']}")
                std = e.get("standard", {})
                for a in e["aussagen"]:
                    for k in ("methode", "konfidenz", "geprueft"):
                        a.setdefault(k, std.get(k))
                    a.setdefault("belege", [])
                    a.setdefault("qualifikatoren", {})
                self.ent[e["id"]] = e
        for f in sorted((DATA / "importe").glob("*.jsonl")):
            for z in f.read_text(encoding="utf-8").splitlines():
                self._importiere(json.loads(z), f)
        self.befunde = self._lade_befunde()
        self._pruefe()
        self.invers = defaultdict(list)  # ziel -> [(quelle_entitaet, aussage)]
        for e in self.ent.values():
            for a in e["aussagen"]:
                if isinstance(a["wert"], dict):
                    self.invers[a["wert"]["ref"]].append((e, a))

    def _importiere(self, e, datei):
        """Importierte Entität; mit "ergaenzung" kommen nur neue Aussagen zur kuratierten Entität dazu."""
        for a in e["aussagen"]:
            for k in ("methode", "konfidenz", "geprueft"):
                a.setdefault(k, e["standard"].get(k))
            a.setdefault("belege", [])
            a.setdefault("qualifikatoren", {})
        if e.get("ergaenzung"):
            alt = self.ent[e["id"]]
            da = {(a["eigenschaft"], json.dumps(a["wert"])) for a in alt["aussagen"]}
            alt["aussagen"] += [a for a in e["aussagen"] if (a["eigenschaft"], json.dumps(a["wert"])) not in da]
        elif e["id"] in self.ent:
            sys.exit(f"Fehler: ID doppelt: {e['id']} ({datei.name})")
        else:
            self.ent[e["id"]] = e

    def _lade_befunde(self):
        out = []
        for f in sorted((DATA / "befunde").glob("*")):
            if f.suffix == ".json":
                out.append(json.loads(f.read_text(encoding="utf-8")))
            elif f.suffix == ".jsonl":
                out += [json.loads(z) for z in f.read_text(encoding="utf-8").splitlines() if z.strip()]
        return out

    def _pruefe(self):
        fehler = []
        for e in self.ent.values():
            for a in e["aussagen"]:
                d = self.eig.get(a["eigenschaft"])
                if not d:
                    fehler.append(f"{e['id']}: unbekannte Eigenschaft '{a['eigenschaft']}'")
                    continue
                if d["typ"] == "ref":
                    if not isinstance(a["wert"], dict):
                        fehler.append(f"{e['id']}.{a['eigenschaft']}: Verweis erwartet")
                        continue
                    z = self.ent.get(a["wert"]["ref"])
                    if not z:
                        fehler.append(f"{e['id']}.{a['eigenschaft']}: Ziel '{a['wert']['ref']}' fehlt")
                    elif "ziel" in d and z["typ"] not in d["ziel"]:
                        fehler.append(f"{e['id']}.{a['eigenschaft']}: Ziel ist {z['typ']}, erlaubt {d['ziel']}")
                for b in a["belege"]:
                    if b not in self.quellen:
                        fehler.append(f"{e['id']}.{a['eigenschaft']}: Beleg '{b}' fehlt in quellen.json")
        for b in self.befunde:
            z = b["match"].get("ziel")
            if z and z not in self.ent:
                print(f"Warnung: Befund {b['id']}: Ziel {z} unbekannt, wird nicht angehängt")
        if fehler:
            sys.exit("Fehler im Datenbestand:\n  " + "\n  ".join(fehler))

    # Hilfsfunktionen
    def aus(self, e, eig):
        return [a for a in e["aussagen"] if a["eigenschaft"] == eig]

    def wert(self, e, eig, default=None):
        """Bester Wert: höchste Konfidenz."""
        l = sorted(self.aus(e, eig), key=lambda a: -(a["konfidenz"] or 0))
        return l[0]["wert"] if l else default

    def ref(self, e, eig):
        return [self.ent[a["wert"]["ref"]] for a in self.aus(e, eig) if isinstance(a["wert"], dict)]

    def von(self, ziel_id, eig):
        return [q for q, a in self.invers[ziel_id] if a["eigenschaft"] == eig]

    def werk_von(self, e, tiefe=0):
        if e["typ"] == "werk" or tiefe > 6:
            return e if e["typ"] == "werk" else None
        for k in AUFWAERTS:
            for z in self.ref(e, k):
                w = self.werk_von(z, tiefe + 1)
                if w:
                    return w
        return None

    def pfad_oben(self, e):
        """Kette Werk > Fassung > Ausgabe > … für die Brotkrumen."""
        kette, cur = [], e
        for _ in range(6):
            nxt = next((z for k in AUFWAERTS for z in self.ref(cur, k)), None)
            if not nxt:
                break
            kette.insert(0, nxt)
            cur = nxt
        return kette

    def baum(self, werk):
        """Alle Knoten unterhalb eines Werks (Fassungen, Ausgaben, Digitalisate, Exemplare)."""
        out, offen = [], [werk["id"]]
        while offen:
            i = offen.pop()
            for q, a in self.invers[i]:
                if a["eigenschaft"] in AUFWAERTS and q not in out:
                    out.append(q)
                    offen.append(q["id"])
        return out

    def jahr_sort(self, e):
        j = str(self.wert(e, "jahr", "9999"))
        return int(j[:4]) if j[:4].isdigit() else 9999

    def konflikte(self, e):
        """Eigenschaften mit abweichenden Werten ohne unterscheidende Qualifikatoren."""
        grp = defaultdict(set)
        for a in e["aussagen"]:
            d = self.eig[a["eigenschaft"]]
            if d["typ"] in ("text", "id") and a["eigenschaft"] not in ("merkmal", "namensform", "pseudonym", "region"):
                grp[(a["eigenschaft"], json.dumps(a["qualifikatoren"], sort_keys=True))].add(str(a["wert"]))
        return {k[0] for k, v in grp.items() if len(v) > 1}


class Fussnoten:
    """Nummeriert Belege pro Seite."""
    def __init__(self, quellen):
        self.q, self.liste = quellen, []

    def __call__(self, aussage):
        nr = []
        for b in aussage["belege"]:
            if b not in self.liste:
                self.liste.append(b)
            nr.append(self.liste.index(b) + 1)
        return nr

    def eintraege(self):
        return [(i + 1, b, self.q[b]) for i, b in enumerate(self.liste)]


def href(e, root=""):
    return f"{root}{TYPEN[e['typ']][0]}/{e['id']}.html"


def jsonld(D, e, base):
    url = lambda x: f"{base}{href(x)}#it"
    typ_map = {"werk": "CreativeWork", "fassung": "CreativeWork", "ausgabe": "Book", "digitalisat": "DigitalDocument",
               "exemplar": "ArchiveComponent", "beitrag": "ScholarlyArticle", "person": "Person",
               "verlag": "Organization", "ort": "Place", "periodikum": "Periodical", "thema": "CollectionPage"}
    d = {"@context": "https://schema.org", "@type": typ_map[e["typ"]], "@id": url(e), "name": e["label"]}
    same = []
    for k in ("gnd", "wikidata", "hls", "viaf"):
        v = D.wert(e, k)
        if v:
            same.append(D.eig[k]["url"].format(v).replace("/wiki/", "/entity/") if k == "wikidata" else D.eig[k]["url"].format(v))
    if same:
        d["sameAs"] = same
    m = {"titel": "name", "untertitel": "alternativeHeadline", "beschreibung": "description", "gattung": "genre",
         "sprache": "inLanguage", "jahr": "datePublished", "auflage": "bookEdition", "umfang": "numberOfPages",
         "seiten": "pagination", "lebensdaten": None, "isbn": "isbn", "lizenz": "license", "geschlecht": "gender"}
    for k, s in m.items():
        v = D.wert(e, k)
        if v and s:
            d[s] = v
    r = {"autor": "author", "verlag": "publisher", "erscheinungsort": "locationCreated", "erschienen_in": "isPartOf",
         "fassung_von": "exampleOfWork", "ausgabe_von": "exampleOfWork", "uebersetzung_von": "translationOfWork",
         "bearbeitung_von": "isBasedOn", "bespricht": "about", "handelt_von": "about", "geburtsort": "birthPlace",
         "sterbeort": "deathPlace", "digitalisat_von": "isBasedOn", "sitz": "location"}
    for k, s in r.items():
        z = D.ref(e, k)
        if z:
            d[s] = [{"@id": url(x), "name": x["label"]} for x in z]
    if e["typ"] == "beitrag" and D.aus(e, "bespricht"):
        d["@type"] = "Review"
        d["itemReviewed"] = d.pop("about")
    if e["typ"] == "werk":
        d["workExample"] = [{"@id": url(x), "name": x["label"]} for x in D.baum(e) if x["typ"] in ("fassung", "ausgabe")]
    if e["typ"] == "thema":
        d["hasPart"] = [{"@id": url(x), "name": x["label"]} for x, _ in D.invers[e["id"]]]
    urls = [a["wert"] for a in D.aus(e, "url")]
    if urls:
        d["url"] = urls[0]
    return json.dumps(d, ensure_ascii=False, indent=2).replace("</", "<\\/")


def main():
    site = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    base = site["base_url"]
    D = Daten()

    befunde_ziel = defaultdict(list)
    for b in D.befunde:
        z = b["match"].get("ziel")
        if z in D.ent:
            befunde_ziel[z].append(b)
        elif not z:  # Werk noch nicht erfasst: Befund erscheint bei der Person
            for p in b["match"]["personen"]:
                befunde_ziel[p].append(b)

    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True,
                      undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    env.globals.update(D=D, TYPEN=TYPEN, SPRACHEN=SPRACHEN, href=href, site=site,
                       build_datum=date.today().isoformat())

    if OUT.exists():
        shutil.rmtree(OUT)
    for ordner, *_ in TYPEN.values():
        (OUT / ordner).mkdir(parents=True)
    (OUT / "static").mkdir()
    for f in ("style.css", "tabelle.js"):
        shutil.copy(ROOT / "static" / f, OUT / "static" / f)
    (OUT / ".nojekyll").write_text("")

    def schreibe(pfad, vorlage, **kw):
        root = "../" * pfad.count("/")
        fn = Fussnoten(D.quellen)
        html = env.get_template(vorlage).render(root=root, pfad=pfad, fn=fn, **kw)
        (OUT / pfad).write_text(html, encoding="utf-8")

    for e in D.ent.values():
        werk = D.werk_von(e)
        kontext = {}
        if e["typ"] == "werk":
            knoten = D.baum(e)
            alle = [e] + knoten
            ids = {x["id"] for x in alle}
            rezeption = []
            for x in alle:
                for q, a in D.invers[x["id"]]:
                    if q["typ"] == "beitrag" and a["eigenschaft"] in ("bespricht", "handelt_von", "erwaehnt"):
                        rezeption.append((q, a, x))
            # pro Beitrag die stärkste Relation behalten
            rang = {"bespricht": 0, "handelt_von": 1, "erwaehnt": 2}
            beste = {}
            for q, a, x in rezeption:
                r = rang[a["eigenschaft"]]
                if q["id"] not in beste or r < beste[q["id"]][0]:
                    beste[q["id"]] = (r, q, [(a, x)])
                elif r == beste[q["id"]][0]:
                    beste[q["id"]][2].append((a, x))
            rez = sorted(((q, ziele) for _, q, ziele in beste.values()), key=lambda t: D.jahr_sort(t[0]))
            kontext = dict(
                fassungen=sorted([x for x in D.von(e["id"], "fassung_von")], key=D.jahr_sort),
                uebersetzungen=[x for x in knoten if D.aus(x, "uebersetzung_von")],
                rezeption_zeitgen=[t for t in rez if D.jahr_sort(t[0]) <= 1914],
                forschung=[t for t in rez if D.jahr_sort(t[0]) > 1914],
                befunde=[b for i in ids for b in befunde_ziel[i]],
                themen=sorted({t["id"]: t for x in alle for t in D.ref(x, "thema")}.values(), key=lambda t: t["label"]),
            )
        elif e["typ"] == "thema":
            zug = [q for q, a in D.invers[e["id"]] if a["eigenschaft"] == "thema"]
            nach_werk = defaultdict(list)
            for q in zug:
                w = D.werk_von(q) or q
                nach_werk[w["id"]].append(q)
            werke = sorted((D.ent[w] for w in nach_werk), key=lambda w: (D.jahr_sort(D.ent[nach_werk[w['id']][0]['id']]), w["label"]))
            personen = list({p["id"]: p for w in werke for p in D.ref(w, "autor")}.values())
            verw = Counter(t["id"] for w in werke for x in [w] + D.baum(w) for t in D.ref(x, "thema") if t["id"] != e["id"])
            kontext = dict(werke=werke, nach_werk=nach_werk, personen=personen,
                           verwandte=[(D.ent[t], n) for t, n in verw.most_common()])
        elif e["typ"] == "person":
            verfasst = D.von(e["id"], "autor")
            kontext = dict(werke=sorted([x for x in verfasst if x["typ"] == "werk"], key=lambda w: w["label"]),
                           beitraege=sorted([x for x in verfasst if x["typ"] == "beitrag"], key=D.jahr_sort),
                           ueber=[q for q, a in D.invers[e["id"]] if a["eigenschaft"] in ("handelt_von", "bespricht")])
        inverse = defaultdict(list)
        for q, a in D.invers[e["id"]]:
            inverse[a["eigenschaft"]].append(q)
        schreibe(href(e), "entitaet.html", e=e, werk=werk, oben=D.pfad_oben(e), inverse=inverse,
                 konflikte=D.konflikte(e), befunde_hier=befunde_ziel[e["id"]], k=kontext,
                 jsonld=jsonld(D, e, base))

    # Werkliste mit Filtern: Jahr, Autor:in, Titel, Verweise, Digitalisate
    volltext = json.loads((DATA / "abgleich_volltext.json").read_text(encoding="utf-8"))
    abgl = {z["werk"]: z for z in json.loads((DATA / "abgleich.json").read_text(encoding="utf-8"))["zeilen"] if z["gefunden"]}
    zeilen = []
    for w in (e for e in D.ent.values() if e["typ"] == "werk"):
        knoten = D.baum(w)
        j = D.jahr_sort(w)
        if j == 9999:
            j = min((D.jahr_sort(x) for x in knoten if x["typ"] == "ausgabe"), default=9999)
        personen = D.ref(w, "autor")
        dig = defaultdict(list)
        for x in knoten:
            if x["typ"] == "digitalisat" and D.wert(x, "url"):
                for a in D.aus(x, "format"):
                    dig[a["wert"]].append(x)
        katalog = [(abs(D.jahr_sort(x) - j), D.wert(x, "url"), D.wert(x, "jahr")) for x in knoten
                   if x["typ"] == "ausgabe" and "swisscovery" in str(D.wert(x, "url"))]
        ids = {w["id"]} | {x["id"] for x in knoten}
        b = next((b for i in sorted(ids) for b in befunde_ziel[i]), None)
        z = abgl.get(w["id"])
        v = volltext.get(w["id"])
        if b:
            s = b["quelle"]
            chronik_v = (f"../chronik/{s['jahrgang']}-{2 * s['seite_scan'] - 9:03d}.html", f"{s['jahrgang']}, Sp. {s['seite']}")
        else:
            chronik_v = (z["scan"], f"{z['jahrgang']}, Sp. {z['spalte']}") if z else None
        if not chronik_v and v and v["treffer"]:
            t = v["treffer"][0]
            chronik_v = (t["scan"], f"{t['jahrgang']}, " + (f"Sp. {t['spalten']}" if t["spalten"] else f"Blatt {t['blatt']}")
                         + ("" if t["art"] == "eintrag" else ", erwähnt"))
        if b or z or v and v["status"] in ("verzeichnet", "später verzeichnet"):
            c = "ja"
        elif v and v["status"] == "erwähnt":
            c = "erw"
        else:
            c = "nein" if v and v["status"] == "nicht gefunden" else ""
        zeilen.append(dict(w=w, jahr=j if j != 9999 else None, fraglich=any((a["konfidenz"] or 1) < 0.6 for a in D.aus(w, "jahr")), personen=personen,
                           g="".join(sorted({{"weiblich": "w", "männlich": "m"}.get(D.wert(p, "geschlecht"), "") for p in personen})),
                           z="ohne" if j == 9999 else "vor" if j < 1880 else "nach" if j > 1930 else str(j // 10 * 10),
                           dig=dig, katalog=min(katalog) if katalog else None, n_katalog=len(katalog), chronik=chronik_v, c=c,
                           gnd=[D.wert(p, "gnd") for p in personen if D.wert(p, "gnd")]))
    zeilen.sort(key=lambda z: (z["jahr"] or 9999, z["personen"][0]["id"] if z["personen"] else "", z["w"]["label"].lower()))
    zahl = Counter(k for z in zeilen for k in [*z["g"], z["z"], *z["dig"], "c-" + z["c"]])

    # Personenliste: dieselben Filter, Werte aus den Werkzeilen
    nach_person = defaultdict(list)
    for z in zeilen:
        for p in z["personen"]:
            nach_person[p["id"]].append(z)
    pzeilen = []
    for p in (e for e in D.ent.values() if e["typ"] == "person"):
        zz = nach_person[p["id"]]
        belege = {b for a in p["aussagen"] for b in a["belege"]}
        herkunft = (["liste"] if "montes-gold" in belege else []) + (["bla"] if "bla" in belege else []) + \
                   (["chronik"] if any(t["id"] == "chronik-kandidaten" for t in D.ref(p, "thema")) else [])
        leben = D.wert(p, "lebensdaten") or ""
        geb = re.match(r"\D*(\d{3,4})", leben)
        jahre = [z["jahr"] for z in zz if z["jahr"]]
        chron = befunde_ziel[p["id"]] and befunde_ziel[p["id"]][0]
        if chron:
            s_ = chron["quelle"]
            chron = (f"../chronik/{s_['jahrgang']}-{2 * s_['seite_scan'] - 9:03d}.html", f"{s_['jahrgang']}, Sp. {s_['seite']}")
        else:
            chron = next((z["chronik"] for z in sorted(zz, key=lambda z: z["jahr"] or 9999) if z["chronik"] and z["c"] == "ja"), None)
        dig = defaultdict(list)
        for z in zz:
            for f, xs in z["dig"].items():
                dig[f] += xs
        bla = next((a["wert"] for a in D.aus(p, "url") if "bla.ub.unibas.ch" in a["wert"]), None)
        nachname = p["label"].split()[-1] if p["label"] else p["id"]
        pzeilen.append(dict(p=p, sortname=f"{nachname} {p['label']}", leben=leben, geb=int(geb.group(1)) if geb else None,
                            g={"weiblich": "w", "männlich": "m"}.get(D.wert(p, "geschlecht"), ""),
                            region=", ".join(a["wert"] for a in D.aus(p, "region")), herkunft=herkunft,
                            n=len(zz), von=min(jahre, default=None), bis=max(jahre, default=None),
                            c="ja" if chron or any(z["c"] == "ja" for z in zz) else "erw" if any(z["c"] == "erw" for z in zz) else
                              "nein" if any(z["c"] == "nein" for z in zz) else "", chronik=chron, dig=dig,
                            gnd=D.wert(p, "gnd"), wikidata=D.wert(p, "wikidata"), bla=bla))
    pzeilen.sort(key=lambda z: z["sortname"].lower())
    pzahl = Counter(k for z in pzeilen for k in [z["g"], *z["herkunft"], *z["dig"], "c-" + z["c"]])

    for typ, (ordner, sg, pl) in TYPEN.items():
        if typ == "werk":
            schreibe("werke/index.html", "werkliste.html", zeilen=zeilen, zahl=zahl, jsonld=None)
            continue
        if typ == "person":
            schreibe("personen/index.html", "personenliste.html", zeilen=pzeilen, zahl=pzahl, jsonld=None)
            continue
        liste = sorted((e for e in D.ent.values() if e["typ"] == typ), key=lambda e: e["id"] if typ == "person" else (D.jahr_sort(e), e["label"]))
        schreibe(f"{ordner}/index.html", "liste.html", typ=typ, liste=liste, titel=pl, jsonld=None)

    # Chronik: eine Seite je Blatt (zwei gedruckte Spalten)
    (OUT / "chronik").mkdir()
    blaetter = defaultdict(list)
    for b in D.befunde:
        blaetter[(b["quelle"]["jahrgang"], b["quelle"]["seite_scan"])].append(b)
    chronik = []
    for (jg, blatt), bs in sorted(blaetter.items()):
        links = min(b["quelle"]["seite"] for b in bs)
        links -= (links + 1) % 2
        chronik.append({"jahrgang": jg, "spalten": f"{links}–{links + 1}", "pfad": f"chronik/{jg}-{links:03d}.html", "befunde": bs})
    for n, s in enumerate(chronik):
        schreibe(s["pfad"], "chronik.html", s=s, vor=chronik[n - 1] if n else None,
                 nach=chronik[n + 1] if n + 1 < len(chronik) else None, jsonld=None)
    schreibe("abgleich.html", "abgleich.html", jsonld=None,
             ab=json.loads((DATA / "abgleich.json").read_text(encoding="utf-8")), vt=volltext,
             baende=json.loads((DATA / "baende_blcs.json").read_text(encoding="utf-8")),
             vt_jahre=sorted({v["jahr"] for v in volltext.values()}))
    schreibe("chronik/index.html", "chronik_index.html", chronik=chronik,
             abdeckung=json.loads((DATA / "abdeckung_blcs.json").read_text(encoding="utf-8")), jsonld=None)

    werke = sorted((e for e in D.ent.values() if e["typ"] == "werk" and not e.get("import")), key=lambda e: e["label"])
    alle_aussagen = [a for e in D.ent.values() for a in e["aussagen"]]
    stat = {"entitaeten": len(D.ent), "aussagen": len(alle_aussagen),
            "mit_beleg": sum(1 for a in alle_aussagen if a["belege"]),
            "geprueft": sum(1 for a in alle_aussagen if a["geprueft"]),
            "quellen": len(D.quellen), "befunde": len(D.befunde),
            "nach_typ": {pl: sum(1 for e in D.ent.values() if e["typ"] == t) for t, (_, _, pl) in TYPEN.items()}}
    schreibe("index.html", "index.html", werke=werke, stat=stat,
             themen=[e for e in D.ent.values() if e["typ"] == "thema"],
             jsonld=json.dumps({"@context": "https://schema.org", "@type": "WebSite", "name": site["site_title"], "url": base}, ensure_ascii=False))

    (OUT / "data.json").write_text(json.dumps({"eigenschaften": D.eig, "quellen": D.quellen,
                                               "entitaeten": list(D.ent.values()), "befunde": D.befunde},
                                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    seiten = sorted(str(p.relative_to(OUT)).replace("\\", "/") for p in OUT.rglob("*.html"))
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"  <url><loc>{base}{s}</loc></url>\n" for s in seiten) + "</urlset>\n", encoding="utf-8")
    print(f"{len(seiten)} Seiten gebaut: {stat['entitaeten']} Entitäten, {stat['aussagen']} Aussagen "
          f"({stat['mit_beleg']} mit Beleg), {stat['quellen']} Quellen, {stat['befunde']} Befunde")


if __name__ == "__main__":
    main()
