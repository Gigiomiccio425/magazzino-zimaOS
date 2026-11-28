// Finestra di scelta dopo una ricerca o una scansione (codice, QR o testo letto):
// pezzi già in magazzino (apri o aggiungine uno uguale) e modelli del catalogo (nuovo componente compilato).
(function () {
  "use strict";
  var MAG = window.MAG = window.MAG || {};

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function link(href, cls, text) { var a = el("a", cls, text); a.href = href; return a; }

  // Lista riutilizzabile: rende i risultati di /match dentro `box`. mode "new" = per aggiungere un pezzo.
  MAG.renderMatches = function (box, data, mode) {
    box.textContent = "";
    var any = false;
    if (data.existing && data.existing.length) {
      any = true;
      box.appendChild(el("h3", "chooser__group", "Già in magazzino"));
      var ul = el("ul", "chooser__list");
      data.existing.forEach(function (c) {
        var li = el("li", "chooser__item");
        var main = link(mode === "new" ? c.clone : c.url, "chooser__main");
        main.appendChild(el("span", "chooser__name", c.name));
        var meta = [c.tag, c.serial, c.place, c.quantity != null ? c.quantity + " pz" : ""].filter(Boolean).join(" · ");
        main.appendChild(el("span", "chooser__meta mono", (mode === "new" ? "Aggiungine uno uguale · " : "") + meta));
        li.appendChild(main);
        li.appendChild(link(mode === "new" ? c.url : c.clone, "btn btn--outline btn--sm chooser__side",
          mode === "new" ? "Apri" : "+ Uguale"));
        ul.appendChild(li);
      });
      box.appendChild(ul);
    }
    if (data.presets && data.presets.length) {
      any = true;
      box.appendChild(el("h3", "chooser__group", "Modelli dal catalogo"));
      var ul2 = el("ul", "chooser__list");
      data.presets.forEach(function (p) {
        var li = el("li", "chooser__item");
        var main = link(p.url, "chooser__main");
        main.appendChild(el("span", "chooser__name", p.name));
        main.appendChild(el("span", "chooser__meta mono", ["Nuovo componente", p.part, p.category].filter(Boolean).join(" · ")
          + (p.id === data.recognized ? " · riconosciuto dalla sigla" : "")));
        li.appendChild(main);
        ul2.appendChild(li);
      });
      box.appendChild(ul2);
    }
    return any;
  };

  // Finestra: MAG.chooseMatch("KVR26N19S8/16", {mode: "open"|"new"})
  MAG.chooseMatch = function (value, opts) {
    opts = opts || {};
    var dlg = el("dialog", "mag-dialog chooser");
    dlg.setAttribute("aria-labelledby", "chooser-title");
    var box = el("div", "chooser__box");
    var head = el("div", "chooser__head");
    var title = el("h2", "mag-dialog__title", "Risultati per");
    title.id = "chooser-title";
    head.appendChild(title);
    var close = el("button", "btn btn--outline btn--sm", "Chiudi");
    close.type = "button";
    head.appendChild(close);
    box.appendChild(head);
    box.appendChild(el("p", "chooser__query mono", value));
    var body = el("div", "chooser__body", "Cerco…");
    box.appendChild(body);
    var foot = el("div", "chooser__foot");
    foot.appendChild(link("/components?q=" + encodeURIComponent(value), "btn btn--outline", "Cerca nella lista"));
    foot.appendChild(link("/components/new?part=" + encodeURIComponent(value), "btn btn--red", "Nuovo componente"));
    box.appendChild(foot);
    dlg.appendChild(box);
    document.body.appendChild(dlg);
    function done() { if (dlg.open) dlg.close(); dlg.remove(); }
    close.addEventListener("click", done);
    dlg.addEventListener("cancel", done);
    dlg.showModal();
    close.focus();
    MAG.fetchJSON("/match?v=" + encodeURIComponent(value)).then(function (r) {
      var data = r.data || {};
      if (!MAG.renderMatches(body, data, opts.mode)) {
        body.textContent = "";
        body.appendChild(el("p", "muted", "Niente in magazzino e nessun modello del catalogo corrisponde. Puoi cercare nella lista o creare un componente nuovo."));
      }
      var first = body.querySelector("a");
      if (first) first.focus();
    }).catch(function () { body.textContent = "Errore di rete."; });
  };
})();
