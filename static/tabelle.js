/* Filter mit Pillen, Suche und Sortierung für Tabellen der Bibliochronik.
   Pillen: <button data-f="g" data-w="w">; Gruppen mit data-einzeln am Container erlauben nur eine Wahl.
   Zeilen: data-<f>="wert1 wert2"; Suchtext aus Zellen mit class="such".
   Spaltenköpfe: <th data-sort="zahl|text"><button>…</button>; Sortierwert aus data-s der Zelle, sonst ihr Text.
   Der Stand steht in der URL (?g=w&d=IMG,TEI&s=2-&q=…). */
(function () {
  var tab = document.querySelector("table[data-filter]");
  if (!tab) return;
  var koerper = tab.tBodies[0], zeilen = Array.from(koerper.rows), urform = zeilen.slice();
  var knoepfe = Array.from(document.querySelectorAll("#filter [data-f]")), koepfe = Array.from(tab.tHead.rows[0].cells);
  var suche = document.getElementById("suche"), stand = document.getElementById("stand"), leeren = document.getElementById("leeren");
  var einheit = tab.dataset.filter.split("|");
  var norm = function (t) { return t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""); };
  var felder = Array.from(new Set(knoepfe.map(function (b) { return b.dataset.f; })));
  var einzeln = {};
  knoepfe.forEach(function (b) { if (b.closest("[data-einzeln]")) einzeln[b.dataset.f] = true; });
  zeilen.forEach(function (r) {
    r.text = norm(Array.from(r.querySelectorAll(".such")).map(function (c) { return c.textContent; }).join(" "));
    r.werte = {};
    felder.forEach(function (f) { r.werte[f] = (r.dataset[f] || "").split(" ").filter(Boolean); });
  });
  var p = new URLSearchParams(location.search), wahl = {};
  felder.forEach(function (f) { wahl[f] = (p.get(f) || "").split(",").filter(Boolean); });
  var sort = (p.get("s") || "").match(/^(\d+)(-?)$/);
  sort = sort ? { k: +sort[1], ab: sort[2] === "-" } : null;
  suche.value = p.get("q") || "";

  function wert(r, k) {
    var c = r.cells[k];
    return c.dataset.s !== undefined ? c.dataset.s : c.textContent.trim();
  }
  function sortiere() {
    var liste = urform.slice();
    if (sort) {
      var zahl = koepfe[sort.k].dataset.sort === "zahl";
      liste.sort(function (a, b) {
        var x = wert(a, sort.k), y = wert(b, sort.k);
        if (x === "" || y === "") return (x === "") - (y === "");  // leere Werte immer zuletzt
        var d = zahl ? parseFloat(x) - parseFloat(y) : x.localeCompare(y, "de", { sensitivity: "base" });
        return sort.ab ? -d : d;
      });
    }
    liste.forEach(function (r) { koerper.appendChild(r); });
    koepfe.forEach(function (th, k) {
      if (th.dataset.sort) th.setAttribute("aria-sort", sort && sort.k === k ? (sort.ab ? "descending" : "ascending") : "none");
    });
  }
  function zeige() {
    var worte = norm(suche.value).split(/\s+/).filter(Boolean), n = 0, frauen = 0;
    zeilen.forEach(function (r) {
      var da = felder.every(function (f) { return !wahl[f].length || wahl[f].some(function (w) { return r.werte[f].includes(w); }); }) &&
        worte.every(function (w) { return r.text.includes(w); });
      r.hidden = !da;
      if (da) { n++; if (r.werte.g && r.werte.g.includes("w")) frauen++; }
    });
    knoepfe.forEach(function (b) {
      b.setAttribute("aria-pressed", b.dataset.w ? wahl[b.dataset.f].includes(b.dataset.w) : !wahl[b.dataset.f].length);
    });
    var aktiv = felder.some(function (f) { return wahl[f].length; }) || worte.length;
    stand.textContent = (n === zeilen.length ? n + " " + einheit[1] : n + " von " + zeilen.length + " " + einheit[2]) +
      ("g" in wahl && !wahl.g.length && n ? ", " + Math.round(100 * frauen / n) + " % Frauen" : "");
    leeren.hidden = !aktiv;
    var q = new URLSearchParams();
    felder.forEach(function (f) { if (wahl[f].length) q.set(f, wahl[f].join(",")); });
    if (sort) q.set("s", sort.k + (sort.ab ? "-" : ""));
    if (suche.value) q.set("q", suche.value);
    var s = q.toString().replace(/%2C/g, ",");
    try { history.replaceState(null, "", location.pathname + (s ? "?" + s : "")); } catch (e) {}
  }
  knoepfe.forEach(function (b) {
    b.addEventListener("click", function () {
      var f = b.dataset.f, w = b.dataset.w;
      if (!w) wahl[f] = [];
      else if (wahl[f].includes(w)) wahl[f] = wahl[f].filter(function (x) { return x !== w; });
      else wahl[f] = einzeln[f] ? [w] : wahl[f].concat(w);
      zeige();
    });
  });
  koepfe.forEach(function (th, k) {
    var b = th.querySelector("button");
    if (!b) return;
    b.addEventListener("click", function () {
      // erster Klick aufsteigend, zweiter absteigend, dritter zurück zur Grundordnung
      sort = !sort || sort.k !== k ? { k: k, ab: false } : !sort.ab ? { k: k, ab: true } : null;
      sortiere(); zeige();
    });
  });
  suche.addEventListener("input", zeige);
  leeren.addEventListener("click", function () { felder.forEach(function (f) { wahl[f] = []; }); suche.value = ""; zeige(); });
  document.getElementById("filter").hidden = false;
  sortiere(); zeige();
})();
