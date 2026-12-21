"""Sucht die Werke der Liste (Erscheinungsjahr 1877–1900) im Volltext der «Bibliographie und literarischen Chronik der Schweiz».

Eingabe:  rohdaten/paddle/<band>/<band>_<blatt>.paddle.txt (PaddleOCR, Jg. 1871–1900, Projekt Montes, Textausgabe vom 21.12.2026 neu gebaut)
          rohdaten/blcs/bibliographieund10unse_djvu.xml (Ersatz für Jg. 1880, falls Paddle fehlt)
          data/importe/montes.jsonl, data/abgleich.json (am Scan geprüfte Zuordnungen 1880–1881 gehen vor)
Ausgabe:  data/abgleich_volltext.json, data/baende_blcs.json (Band -> Jahrgänge und Blätter)
Regel:    Titelanfang (mindestens 6 Zeichen, ohne Leerzeichen und Akzente) in bis zu drei aufeinanderfolgenden Zeilen,
          Nachname oder bekanntes Pseudonym höchstens drei Zeilen davor oder danach.
          «Eintrag»: eine Zeile in der Nähe beginnt mit dem Nachnamen oder mit einem Strich nach einem Eintrag derselben Person.
          Sonst «Erwähnung» (Heftinhalt, Besprechung, Anzeige). Der Jahrgang eines Blatts folgt aus dem letzten Heftkopf.
Aufruf:   python scripts/volltext_abgleich.py, nach montes_importieren.py
"""
import collections
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PADDLE = ROOT / "rohdaten" / "paddle"
KOPF = re.compile(r"\b(18[789]\d|1900)\s*[.,]?\s*[-—–]+\s*N|ann[ée]e\W+(18[789]\d|1900)|(18[789]\d|1900)\W{0,4}N[°o0]\s*\d")
PSEUDONYM = {"spitteler-carl": ["tandem"], "rueetschi-bizius-marie-henriette": ["walden"], "schwerzenbach-bertha-von": ["bvsch"],
             "berlepsch-maria-goswina": ["berlepsch"], "muralt-wegmann-lily": ["willner", "muralt"]}
HATHI = {"hvd32044092517358": "hvd.32044092517358"}
VON, BIS = 1870, 1900
# hvd: ab seq 231 Jg. 1901 und Duplikate (Auskunft Montes, 21.12.2026)
AUSSERHALB = set()


def norm(t):
    t = unicodedata.normalize("NFKD", (t or "").lower().replace("ß", "ss").replace("ſ", "s"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    for a, b in (("th", "t"), ("ae", "a"), ("oe", "o"), ("ue", "u")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]", "", t)


def blaetter():
    for d in sorted(PADDLE.iterdir()):
        for f in sorted(d.glob("*.paddle.txt")):
            yield d.name, int(f.name[-15:-11]), f.read_text(encoding="utf-8").split("\n")
    if (PADDLE / "bibliographieund10unse").exists():
        return
    for o in ET.parse(ROOT / "rohdaten/blcs/bibliographieund10unse_djvu.xml").getroot().iter("OBJECT"):
        nr = int(re.search(r"_(\d{4})\.djvu", o.find("PARAM[@name='PAGE']").get("value")).group(1))
        yield "bibliographieund10unse", nr, [" ".join(w.text or "" for w in l.iter("WORD")) for l in o.iter("LINE")]


def lade():
    B, band, jahr = [], None, None
    for b, nr, L in blaetter():
        if (b, nr) in AUSSERHALB or b in HATHI and nr > 230:
            continue
        if b != band:
            band, jahr = b, None
        kopf = " ".join(L[:6])
        reg = bool(re.search(r"INHALTSVERZ|TABLE ALPHA|REGISTER", kopf))
        m = KOPF.search(kopf)
        if m and not reg:
            y = int(next(g for g in m.groups() if g))
            if jahr is None or jahr <= y <= jahr + 1:
                jahr = y
        sp = re.match(r"\s*(\d{1,3})\b.*?\b(\d{1,3})\s*$", L[0] if L else "")
        spalten = f"{sp.group(1)}–{sp.group(2)}" if sp and int(sp.group(2)) == int(sp.group(1)) + 1 else None
        N = [norm(x) for x in L]
        B.append({"band": b, "blatt": nr, "jahr": jahr, "reg": reg, "spalten": spalten, "L": L, "N": N, "alles": "".join(N)})
    return B


def scan(band, blatt):
    if band in HATHI:
        return f"https://babel.hathitrust.org/cgi/pt?id={HATHI[band]}&seq={blatt}"
    jp2 = f"{band}%2F{band}_jp2.zip%2F{band}_jp2%2F{band}_{blatt:04d}.jp2"
    return f"https://iiif.archive.org/image/iiif/3/{jp2}/full/max/0/default.jpg"


def suche(arg):
    wid, kern, namen, j = arg
    treffer = []
    for b in B:
        if b["jahr"] is None or b["jahr"] < j - 1 or b["reg"] or kern not in b["alles"]:
            continue
        for i in range(len(b["N"])):
            # Treffer an der Zeile, in der der Titel beginnt
            if kern not in "".join(b["N"][i:i + 3]) or kern in "".join(b["N"][i + 1:i + 3]):
                continue
            umg = b["N"][max(0, i - 3):i + 4]
            if not any(n in "".join(umg) for n in namen):
                continue
            eintrag = False
            for k in range(max(0, i - 2), i + 1):
                z = b["N"][k]
                if any(z.startswith(n) for n in namen):
                    eintrag = True
                elif re.match(r"\s*[-—–_]", b["L"][k]) and any(n in "".join(b["N"][max(0, k - 8):k]) for n in namen):
                    eintrag = True
            treffer.append({"jahrgang": b["jahr"], "band": b["band"], "blatt": b["blatt"], "spalten": b["spalten"],
                            "art": "eintrag" if eintrag else "erwaehnung", "text": " / ".join(b["L"][max(0, i - 1):i + 3])[:260],
                            "scan": scan(b["band"], b["blatt"])})
    treffer.sort(key=lambda t: (t["jahrgang"], t["art"] != "eintrag"))
    return wid, treffer


def init(b):
    global B
    B = b


def main():
    B = lade()
    ent = [json.loads(z) for z in (ROOT / "data/importe/montes.jsonl").read_text(encoding="utf-8").splitlines()]
    pers = {e["id"]: e for e in ent if e["typ"] == "person"}
    wert = lambda e, k: next((a["wert"] for a in e["aussagen"] if a["eigenschaft"] == k), None)
    werke = {}
    for e in ent:
        if e["typ"] != "werk" or e.get("ergaenzung"):
            continue
        j, a = wert(e, "jahr"), wert(e, "autor")
        if j and j.isdigit() and VON <= int(j) <= BIS and a:
            werke[e["id"]] = (e["label"], int(j), a["ref"])
    for i, (t, j, p) in {"meyer-heilige": ("Der Heilige", 1880, "meyer-conrad-ferdinand"),
                         "spyri-heidi-1": ("Heidi's Lehr- und Wanderjahre", 1880, "spyri-johanna"),
                         "spitteler-prometheus": ("Prometheus und Epimetheus", 1881, "spitteler-carl")}.items():
        werke[i] = (t, j, p)
    auftraege, out = [], {}
    for wid, (titel, j, p) in werke.items():
        kern = norm(re.split(r"[.:;(]|, (?:Roman|Novelle|Erz)| - ", titel)[0])
        if len(kern) < 6:
            out[wid] = {"jahr": j, "status": "zu kurz", "treffer": []}
            continue
        nach = pers[p]["label"].split()[-1] if p in pers else p.split("-")[0]
        namen = {norm(nach)} | {norm(x) for x in nach.split("-")} | set(PSEUDONYM.get(p, []))
        auftraege.append((wid, kern, sorted(n for n in namen if len(n) >= 4), j))
    with ProcessPoolExecutor(6, initializer=init, initargs=(B,)) as pool:
        for wid, tr in pool.map(suche, auftraege, chunksize=8):
            j = werke[wid][1]
            e = [t for t in tr if t["art"] == "eintrag"]
            if any(t["jahrgang"] <= j + 2 for t in e):
                status = "verzeichnet"
            elif e:
                status = "später verzeichnet"
            elif tr:
                status = "erwähnt"
            else:
                status = "nicht gefunden"
            out[wid] = {"jahr": j, "status": status, "treffer": (e or tr)[:5], "n": len(tr)}
    # am Scan geprüfte Zuordnungen 1880–1881 haben Vorrang
    for z in json.loads((ROOT / "data/abgleich.json").read_text(encoding="utf-8"))["zeilen"]:
        if z["werk"] in out and z["gefunden"]:
            o = out[z["werk"]]
            o["geprueft_am_scan"] = {"jahrgang": z["jahrgang"], "spalte": z["spalte"], "scan": z["scan"], "notiz": z.get("notiz")}
            o["status"] = "verzeichnet" if z["jahrgang"] <= o["jahr"] + 2 else "später verzeichnet"
    baende = collections.defaultdict(lambda: {"jahrgaenge": collections.Counter(), "blaetter": 0})
    for b in B:
        baende[b["band"]]["blaetter"] += 1
        if b["jahr"]:
            baende[b["band"]]["jahrgaenge"][b["jahr"]] += 1
    baende = {k: {"blaetter": v["blaetter"], "jahrgaenge": sorted(y for y, n in v["jahrgaenge"].items() if n >= 8),
                  "quelle": "HathiTrust" if k in HATHI else "Internet Archive",
                  "url": f"https://hdl.handle.net/2027/{HATHI[k]}" if k in HATHI else f"https://archive.org/details/{k}",
                  "ocr": "Internet Archive (djvu)" if k == "bibliographieund10unse" else "PaddleOCR"} for k, v in sorted(baende.items())}
    (ROOT / "data/abgleich_volltext.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (ROOT / "data/baende_blcs.json").write_text(json.dumps(baende, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    c = collections.Counter(o["status"] for o in out.values())
    print(len(out), "Werke", dict(c))
    for k, v in baende.items():
        print(" ", k, v["blaetter"], v["jahrgaenge"])


if __name__ == "__main__":
    main()
