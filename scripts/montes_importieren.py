"""Übernimmt Gold-Liste, GND-Zuordnung, BLA und Katalog (Projekt Montes) als Entitäten mit Aussagen.

Eingabe:  rohdaten/montes/*.csv (unverändert), data/kandidaten_blcs.json (Einschätzung der Chronik-Funde)
Ausgabe:  data/importe/montes.jsonl, eine Entität pro Zeile. Zeilen mit "ergaenzung": true
          fügen Aussagen zu einer kuratierten Entität in data/ hinzu.
Aufruf:   python scripts/montes_importieren.py, danach scripts/blcs_zu_befunden.py und build.py
"""
import collections
import csv
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROH = ROOT / "rohdaten" / "montes"
DATUM = "2026-12-21"
BLA_BIS = 1910  # Geburtsjahr: Untersuchungszeitraum bis 1930, keine lebenden Personen
WERK_VORHANDEN = {"G0728": "keller-gruene-heinrich", "G0874": "meyer-heilige",
                  "G1304": "spitteler-prometheus", "G1329": "spyri-heidi-1"}
GND_KONFIDENZ = {"eindeutig": ("katalog", 0.95), "bla": ("katalog", 0.9), "llm_hoch": ("llm", 0.85), "llm_mittel": ("llm", 0.6)}
ORT_GLEICH = {"Arlesheim (BL)": "Arlesheim", "Arlesheim BL": "Arlesheim", "Riehen (BS)": "Riehen",
              "Gossau/St. Gallen": "Gossau (SG)"}


def lies(name):
    with open(ROH / f"{name}.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def slug(t, worte=None):
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.lower().replace(a, b)
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
    w = re.findall(r"[a-z0-9]+", t)
    return "-".join(w[:worte] if worte else w)


def titelkern(t):
    return slug(re.split(r"[.:;,(\[/–]| - ", t)[0]).split("-")


def auss(eig, wert, belege, methode="katalog", konf=0.9, **quali):
    a = {"eigenschaft": eig, "wert": wert, "belege": belege, "methode": methode, "konfidenz": konf}
    if quali:
        a["qualifikatoren"] = quali
    return a


def jahr(t):
    return int(t) if re.fullmatch(r"\d{4}", t or "") else None


def spanne(a, b):
    return f"{a or '?'}–{b or '?'}" if a or b else None


KANTONE = {"ZH": "Zürich", "BS": "Basel-Stadt", "BL": "Basel-Landschaft", "BE": "Bern", "LU": "Luzern", "TG": "Thurgau", "AG": "Aargau",
           "SO": "Solothurn", "GR": "Graubünden", "NW": "Nidwalden", "OW": "Obwalden", "AR": "Appenzell Ausserrhoden", "SG": "St. Gallen",
           "ZG": "Zug", "VS": "Wallis", "SH": "Schaffhausen", "SZ": "Schwyz", "GL": "Glarus", "GE": "Genf"}
REGIONEN = {**{k: f"Kanton {v}" for k, v in KANTONE.items()}, "A": "Österreich", "D": "Deutschland", "Elsass": "Elsass"}


def regionen(text):
    """«SG/BS/TG» -> einzelne Regionen. Fragezeichen senkt die Konfidenz, unbekannte Kürzel brechen ab."""
    for teil in re.split(r"[/,]", text or ""):
        kern = teil.strip(" ()?")
        if kern and kern != "-":
            yield REGIONEN[kern], 0.5 if "?" in teil else 0.85


def main():
    ent = collections.OrderedDict()
    stat = collections.Counter()
    vorhanden = {}
    for f in (ROOT / "data").glob("*/*.json"):
        e = json.loads(f.read_text(encoding="utf-8"))
        vorhanden[e["id"]] = e

    def neu(i, typ, label, **kw):
        if i in ent:
            return ent[i]
        e = {"id": i, "typ": typ, "label": label, "import": "montes",
             "standard": {"methode": "katalog", "konfidenz": 0.9, "geprueft": None, "datum": DATUM}, "aussagen": [], **kw}
        if i in vorhanden:
            e["ergaenzung"] = True
        ent[i] = e
        return e

    def ort(text):
        text = ORT_GLEICH.get(text, text)
        for o in vorhanden.values():
            if o["typ"] == "ort" and o["label"] == text:
                return {"ref": o["id"]}
        return {"ref": neu(slug(text), "ort", text)["id"]}

    # Themen (MOCs)
    haupt = neu("erzaehlprosa-1880-1930", "thema", "Deutschschweizer Erzählprosa 1880–1930")
    dekaden = {d: neu(f"erzaehlprosa-{d}er", "thema", f"Deutschschweizer Erzählprosa der {d}er-Jahre") for d in range(1880, 1931, 10)}
    dekaden[1930]["label"] = "Deutschschweizer Erzählprosa 1930"
    neu("bla-nicht-in-liste-2021", "thema", "Basler Autor:innen, die in der Liste von 2021 fehlen")
    neu("chronik-kandidaten", "thema", "Funde der Chronik 1880–1881, die in der Liste von 2021 fehlen")

    # Personen
    gnd = {x["person_key"]: x for x in lies("personen_gnd")}
    pid, gnd_pid, leben = {}, {}, {}
    for g in lies("gold_personen"):
        k, n = g["person_key"], gnd[g["person_key"]]
        e = neu(slug(f"{g['name']} {g['vorname']}"), "person", f"{g['vorname']} {g['name']}".strip())
        pid[k] = e["id"]
        a = e["aussagen"]
        s = n["status"]
        gold, norm = (jahr(g["geburtsjahr"]), jahr(g["sterbejahr"])), (jahr(n["gnd_geb"]), jahr(n["gnd_gest"]))
        leben[k] = tuple(y or x for x, y in zip(gold, norm)) if s != "llm_mittel" else gold
        if not e.get("ergaenzung"):
            if s in ("eindeutig", "bla", "llm_hoch") and any(norm):
                if all(x is None or y is None or x == y for x, y in zip(gold, norm)):
                    a.append(auss("lebensdaten", spanne(*leben[k]), ["montes-gold", "lobid"]))
                else:  # Widerspruch: beide behalten
                    a.append(auss("lebensdaten", spanne(*norm), ["lobid"]))
                    a.append(auss("lebensdaten", spanne(*gold), ["montes-gold"], konf=0.5))
                    stat["Lebensdaten widersprüchlich"] += 1
            elif spanne(*gold):
                a.append(auss("lebensdaten", spanne(*gold), ["montes-gold"], konf=0.8))
        if g["geschlecht"]:
            a.append(auss("geschlecht", {"M": "männlich", "W": "weiblich"}[g["geschlecht"]], ["montes-gold"], konf=0.95))
            stat["Geschlecht " + g["geschlecht"]] += 1
        for r, c in regionen(g["region"]):
            a.append(auss("region", r, ["montes-gold"], konf=c))
        stat["Region vorhanden"] += any(True for _ in regionen(g["region"]))
        if n["gnd"] and s in GND_KONFIDENZ:
            m, c = GND_KONFIDENZ[s]
            gnd_pid[n["gnd"]] = e["id"]
            for eig in ("gnd", "wikidata"):
                if n[eig]:
                    a.append(auss(eig, n[eig], ["lobid"], m, c))
            if n["gnd_name"] and n["gnd_name"] != k and s != "llm_mittel":
                a.append(auss("namensform", n["gnd_name"], ["lobid"], m, c))
            stat["Personen mit GND"] += 1
        else:
            e["notiz"] = "Kein GND-Satz gefunden."
        stat["Personen Gold"] += 1

    leben_id = {pid[k]: v[0] for k, v in leben.items()}

    # BLA
    for b in lies("bla_personen_geprueft"):
        i = gnd_pid.get(b["gnd"]) or pid.get(f"{b['nachname']}, {b['vorname']}")
        geb = jahr(b["geb_jahr"]) or (jahr(b["gnd_lobid_geb"]) if b["gnd_pruefung"] == "ok" else None)
        if i and geb and leben_id.get(i) and leben_id[i] != geb and not b["gnd"] in gnd_pid:
            i = None  # gleicher Name, anderes Geburtsjahr
            stat["BLA Namensgleichheit verworfen"] += 1
        if not i:
            if not geb or geb > BLA_BIS:
                stat["BLA übersprungen (ohne Jahr oder nach %d)" % BLA_BIS] += 1
                continue
            i = slug(f"{b['nachname']} {b['vorname']}")
            e = neu(i, "person", f"{b['vorname']} {b['nachname']}".strip())
            if spanne(geb, jahr(b["tod_jahr"])):
                e["aussagen"].append(auss("lebensdaten", spanne(geb, jahr(b["tod_jahr"])), ["bla"] if b["geb_jahr"] else ["lobid"]))
            if b["gnd"]:
                e["aussagen"].append(auss("gnd", b["gnd"], ["bla", "lobid"], konf=0.95 if b["gnd_pruefung"] == "ok" else 0.5))
                gnd_pid[b["gnd"]] = i
            e["aussagen"].append(auss("thema", {"ref": "bla-nicht-in-liste-2021"}, [], "redaktionell"))
            stat["BLA neu"] += 1
        else:
            stat["BLA in Gold"] += 1
        e = ent[i]
        for sp, eig in (("geb_ort", "geburtsort"), ("tod_ort", "sterbeort")):
            if b[sp] and not e.get("ergaenzung"):
                e["aussagen"].append(auss(eig, ort(b[sp]), ["bla"]))
        e["aussagen"].append(auss("url", b["url"], ["bla"]))

    # Werke
    werke = collections.defaultdict(list)
    for w in lies("gold_werke"):
        k, j = w["person_key"], jahr(w["jahr"])
        i = WERK_VORHANDEN.get(w["werk_id"])
        if not i:
            i = f"{slug(k.split(',')[0])}-{slug(w['titel'], 5)}"
            if i in ent or i in vorhanden:
                i += "-" + w["werk_id"].lower()
        e = neu(i, "werk", w["titel"], fremd_id=w["werk_id"])
        werke[k].append((w, i))
        a = e["aussagen"]
        if not e.get("ergaenzung"):
            q = {"nach": w["quelle"]} if w["quelle"] else {}
            a.append(auss("titel", w["titel"], ["montes-gold"], **q))
            a.append(auss("autor", {"ref": pid[k]}, ["montes-gold"], konf=0.95))
            if w["gattung"] != "unklar":
                a.append(auss("gattung", w["gattung"], ["montes-gold"], konf=0.85))
            if j:
                geb, gest = leben[k]
                seltsam = (geb and j < geb + 15) or (gest and j > gest + 20)
                a.append(auss("jahr", str(j), ["montes-gold"], konf=0.5 if seltsam else 0.85))
                if seltsam:
                    e["notiz"] = f"Jahr {j} passt schlecht zu den Lebensdaten ({spanne(geb, gest)}). Bitte prüfen."
                    stat["Jahr fraglich"] += 1
        if w["im_zeitraum"] == "1" and w["gattung"] != "Nicht-Erzählprosa":
            a.append(auss("thema", {"ref": haupt["id"]}, [], "redaktionell"))
            a.append(auss("thema", {"ref": dekaden[j // 10 * 10]["id"]}, [], "redaktionell"))
            stat["Werke im Thema"] += 1
            stat["davon Gattung unklar"] += w["gattung"] == "unklar"
        stat["Werke Gold"] += 1

    # Katalog: gedruckte Texte, Titelkern gleich, gleiche Person -> Fassung und Ausgaben je Jahr
    kat = collections.defaultdict(list)
    for x in lies("katalog_titel"):
        if x["record_type"] == "a" and "archivgut" not in (x["local_900"] or "") and x["person_key"] in pid:
            kat[x["person_key"]].append(x)
    alle_keys = list(kat)
    voll = set(alle_keys[:-1]) if len(alle_keys) < 200 else set(alle_keys)  # letzte Person der abgeschnittenen Datei unvollständig
    for k in alle_keys:
        for w, i in werke[k]:
            kern = titelkern(w["titel"])
            if k in voll:
                stat["Katalogprobe: Werke"] += 1
            jahre = collections.defaultdict(list)
            for x in kat[k]:
                t = slug(x["title"]).split("-")
                kurz = len(kern) == 1
                if not kern[0] or (titelkern(x["title"]) != kern if kurz else t[:len(kern)] != kern):
                    continue
                if slug(k.split(",")[0]) not in slug(x["creator"] or ""):
                    continue
                m = re.search(r"1[89]\d\d", x["date"] or "")
                if m:
                    jahre[m.group()].append(x)
            if not jahre:
                continue
            stat["Katalogprobe: gefunden"] += k in voll
            if i in vorhanden:
                continue
            f = neu(f"{i}-f1", "fassung", w["titel"])
            f["aussagen"].append(auss("fassung_von", {"ref": i}, [], "redaktionell", 0.8))
            for j, xs in sorted(jahre.items()):
                o = neu(f"{i}-a-{j}", "ausgabe", f"{w['titel']} ({j})")
                o["aussagen"] += [auss("ausgabe_von", {"ref": f["id"]}, ["swisscovery"], konf=0.8),
                                  auss("titel", xs[0]["title"], ["swisscovery"]), auss("jahr", j, ["swisscovery"])]
                o["aussagen"] += [auss("url", "https://swisscovery.slsp.ch/discovery/fulldisplay?vid=41SLSP_NETWORK:VU1_UNION&docid=alma" + m,
                                       ["swisscovery"]) for m in dict.fromkeys(x["mms_id"] for x in xs)]
                stat["Ausgaben aus Katalog"] += 1

    # Kandidat:innen aus der Chronik
    for c in json.loads((ROOT / "data/kandidaten_blcs.json").read_text(encoding="utf-8")):
        if c["gnd"] in gnd_pid or c["id"] in ent:
            raise SystemExit(f"{c['id']} ist kein Neufund, schon vorhanden als {gnd_pid.get(c['gnd'], c['id'])}")
        e = neu(c["id"], "person", c["label"], notiz=c["notiz"])
        a = e["aussagen"]
        a.append(auss("namensform", c["wie_gedruckt"], sorted({i[:9] for i in c["befunde"]}), konf=1.0))
        if c["gnd"]:
            a.append(auss("gnd", c["gnd"], ["lobid"], "llm", c["konfidenz"]))
        if c["lebensdaten"]:
            a.append(auss("lebensdaten", c["lebensdaten"], ["lobid"], "llm", c["konfidenz"]))
        if c["geschlecht"]:
            a.append(auss("geschlecht", c["geschlecht"], ["lobid"], "llm", c["konfidenz"]))
        a.append(auss("art", c["einordnung"], ["lobid"] if c["gnd"] else [], "llm", c["konfidenz"]))
        a.append(auss("thema", {"ref": "chronik-kandidaten"}, [], "redaktionell"))
        stat["Kandidat:innen Chronik"] += 1

    def besch(i, t):
        ent[i]["aussagen"].append(auss("beschreibung", t, ["montes-gold"] if i.startswith("erz") else [], "redaktionell"))
    besch(haupt["id"], f"{stat['Werke im Thema']} Werke der kuratierten Liste von 2021, erschienen 1880–1930. Bei "
          f"{stat['davon Gattung unklar']} ist die Gattung noch unklar.")
    besch("bla-nicht-in-liste-2021", f"Personen aus dem Basler Literarischen Archiv bis Geburtsjahr {BLA_BIS}, die in der Liste von 2021 "
          "nicht vorkommen. Ob sie 1880–1930 Erzählprosa veröffentlicht haben, ist offen.")
    besch("chronik-kandidaten", "Verfasser:innen deutschsprachiger Erzählprosa aus der «Bibliographie und literarischen Chronik der Schweiz» 1880–1881, "
          "die in der Liste von 2021 nicht vorkommen. Ob sie zur Deutschschweiz zählen, entscheidet der Sozialisationsort. Er ist meist noch offen.")
    ziel = ROOT / "data/importe"
    ziel.mkdir(exist_ok=True)
    (ziel / "montes.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in ent.values()), encoding="utf-8", newline="\n")
    print(len(ent), "Entitäten")
    for k, v in stat.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
