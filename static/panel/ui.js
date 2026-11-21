/*
 * Esqueleto nuevo del panel (M10-05) y comportamiento de los componentes (M10-04).
 * Sin dependencias. Todo funciona igual sin JavaScript (enlaces y formularios normales); esto suma
 * el buscador en la barra, los contadores, los atajos «/» y Ctrl/⌘+K y los detalles de accesibilidad.
 */
(function () {
  "use strict";

  // ---------- Buscador global (combobox ARIA 1.2) ----------
  function setupSearch(form) {
    var input = form.querySelector('[role="combobox"]');
    var panel = form.querySelector("[data-search-panel]");
    var list = form.querySelector('[role="listbox"]');
    var status = form.querySelector("[data-search-status]");
    var url = input.getAttribute("data-search-url");
    var timer = null;
    var seq = 0;
    var active = -1;

    function options() {
      return Array.prototype.slice.call(list.querySelectorAll('[role="option"]'));
    }
    function open() {
      panel.hidden = false;
      input.setAttribute("aria-expanded", "true");
    }
    function close() {
      panel.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      active = -1;
    }
    function highlight(index) {
      var opts = options();
      opts.forEach(function (o) {
        o.setAttribute("aria-selected", "false");
      });
      if (!opts.length) return;
      active = (index + opts.length) % opts.length;
      var opt = opts[active];
      opt.setAttribute("aria-selected", "true");
      input.setAttribute("aria-activedescendant", opt.id);
      opt.scrollIntoView({ block: "nearest" });
    }
    function fetchResults() {
      var q = input.value.trim();
      if (q.length < 2) {
        list.innerHTML =
          '<p class="ui-search__hint">Escribí al menos 2 letras: número de pedido, nombre o CUIT, SKU o una palabra de la pregunta.</p>';
        open();
        return;
      }
      var mine = ++seq;
      fetch(url + "?fragmento=1&q=" + encodeURIComponent(q), { headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
        .then(function (r) {
          if (!r.ok) throw new Error(r.status);
          return r.text();
        })
        .then(function (html) {
          if (mine !== seq) return; // llegó tarde: ya hay una búsqueda más nueva
          list.innerHTML = html;
          active = -1;
          open();
          var n = options().length;
          status.textContent = n ? n + " resultados. Usá las flechas para elegir." : "Sin resultados.";
        })
        .catch(function () {
          if (mine !== seq) return;
          list.innerHTML = '<p class="ui-search__hint">No pudimos buscar ahora. Probá de nuevo en un momento.</p>';
          open();
        });
    }

    input.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(fetchResults, 150);
    });
    input.addEventListener("focus", function () {
      if (input.value.trim().length >= 2 && list.innerHTML) open();
    });
    input.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        if (panel.hidden) fetchResults();
        highlight(active + 1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        highlight(active - 1);
      } else if (e.key === "Enter") {
        var opts = options();
        if (active >= 0 && opts[active]) {
          e.preventDefault();
          window.location.href = opts[active].getAttribute("href");
        }
        // sin opción elegida: el formulario va a la página de resultados completa
      } else if (e.key === "Escape") {
        if (!panel.hidden) {
          e.preventDefault();
          close();
        } else {
          input.value = "";
        }
      }
    });
    document.addEventListener("click", function (e) {
      if (!form.contains(e.target)) close();
    });

    // Atajos: «/» (fuera de un campo de texto) y Ctrl/⌘+K.
    document.addEventListener("keydown", function (e) {
      var t = e.target;
      var typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
      if ((e.key === "k" || e.key === "K") && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        input.focus();
        input.select();
      } else if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        input.focus();
        input.select();
      }
    });
  }

  // ---------- Contadores de Mercado Libre en la barra lateral (espacio reservado: no mueven nada) ----------
  function setupCounters(el) {
    var url = el.getAttribute("data-ml-counters");
    function load() {
      fetch(url, { credentials: "same-origin" })
        .then(function (r) {
          return r.ok ? r.json() : {};
        })
        .then(function (counts) {
          document.querySelectorAll(".ui-sidebar [data-count]").forEach(function (slot) {
            var n = counts[slot.getAttribute("data-count")];
            slot.textContent = n ? String(n) : "";
            if (n) slot.setAttribute("aria-label", n + " pendientes");
            else slot.removeAttribute("aria-label");
          });
        })
        .catch(function () {});
    }
    load();
    setInterval(load, 60000);
  }

  function ready(fn) {
    if (document.readyState !== "loading") fn();
    else document.addEventListener("DOMContentLoaded", fn);
  }

  // Volver con «Atrás»: los botones que quedaron «trabajando» se reactivan.
  window.addEventListener("pageshow", function (e) {
    if (!e.persisted) return;
    document.querySelectorAll('button[aria-busy="true"]').forEach(function (b) {
      b.disabled = false;
      b.removeAttribute("aria-busy");
    });
  });

  ready(function () {
    var form = document.querySelector("[data-search]");
    if (form) setupSearch(form);
    var counters = document.querySelector("[data-ml-counters]");
    if (counters) setupCounters(counters);

    // Menú de usuario: se cierra al hacer clic afuera o con Escape.
    document.querySelectorAll("details[data-close-outside]").forEach(function (d) {
      document.addEventListener("click", function (e) {
        if (d.open && !d.contains(e.target)) d.open = false;
      });
      d.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && d.open) {
          d.open = false;
          d.querySelector("summary").focus();
        }
      });
    });

    // Acciones destructivas: confirmar nombrando la consecuencia.
    document.addEventListener("click", function (e) {
      var btn = e.target.closest("[data-confirm]");
      if (btn && !window.confirm(btn.getAttribute("data-confirm"))) e.preventDefault();
    });

    // Éxitos que se cierran solos (los errores nunca).
    document.querySelectorAll("[data-autoclose]").forEach(function (el) {
      setTimeout(function () {
        el.remove();
      }, parseInt(el.getAttribute("data-autoclose"), 10) || 6000);
    });

    // Tabla: «seleccionar todas».
    document.querySelectorAll("[data-select-all]").forEach(function (all) {
      all.addEventListener("change", function () {
        var table = all.closest("table");
        table.querySelectorAll('tbody input[type="checkbox"]').forEach(function (c) {
          c.checked = all.checked;
        });
      });
    });

    // Formulario con errores: el foco va al resumen para que se lea primero.
    var summary = document.querySelector("[data-error-summary]");
    if (summary && !document.querySelector("[data-no-autofocus]")) summary.focus();

    // Al enviar un formulario: el botón queda «trabajando» (respuesta inmediata, evita doble envío).
    document.addEventListener("submit", function (e) {
      var form = e.target;
      // No en: el buscador, formularios que abren otra pestaña (PDF, etiquetas) ni los de HTMX.
      if (e.defaultPrevented || form.matches("[data-search]") || form.target) return;
      if (form.matches("[hx-post],[hx-get],[hx-put],[data-hx-post]")) return;
      var btn = form.querySelector('button[type="submit"], button:not([type])');
      if (btn && !btn.disabled) {
        setTimeout(function () {
          btn.setAttribute("aria-busy", "true");
          btn.disabled = true;
        }, 0);
      }
    });
  });
})();
