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

  // ---------- Atajos de teclado (M10-11): «?» ayuda, «g» + letra para ir a una pantalla, j/k en listas ----------
  function setupShortcuts() {
    if (document.documentElement.getAttribute("data-shortcuts") !== "on") return;
    var dialog = document.querySelector("[data-shortcuts-help]");
    var armed = false;
    var timer = null;
    var current = -1;
    function rows() {
      return Array.prototype.slice.call(document.querySelectorAll(".ui-main .ui-table tbody tr, .ui-main .ui-queue > li, .ui-main .ui-cards > li")).filter(function (r) {
        return r.offsetParent !== null && r.querySelector("a[href]");
      });
    }
    function mark(list, index) {
      list.forEach(function (r) { r.classList.remove("ui-row--active"); });
      if (index < 0 || index >= list.length) return;
      current = index;
      list[index].classList.add("ui-row--active");
      list[index].scrollIntoView({ block: "nearest" });
    }
    function openDialog() {
      if (dialog && typeof dialog.showModal === "function" && !dialog.open) dialog.showModal();
    }
    document.querySelectorAll("[data-open-shortcuts]").forEach(function (b) { b.addEventListener("click", openDialog); });
    document.addEventListener("keydown", function (e) {
      var t = e.target;
      var typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
      if (typing || e.ctrlKey || e.metaKey || e.altKey || (dialog && dialog.open)) return;
      if (armed) {
        armed = false;
        clearTimeout(timer);
        var link = document.querySelector('[data-goto="' + e.key.toLowerCase() + '"]');
        if (link) { e.preventDefault(); window.location.href = link.getAttribute("href"); }
        return;
      }
      if (e.key === "?") { e.preventDefault(); openDialog(); }
      else if (e.key === "g") { armed = true; timer = setTimeout(function () { armed = false; }, 1500); }
      else if (e.key === "j" || e.key === "k") {
        var list = rows();
        if (!list.length) return;
        e.preventDefault();
        mark(list, e.key === "j" ? Math.min(current + 1, list.length - 1) : Math.max(current - 1, 0));
      } else if (e.key === "Enter" && current >= 0) {
        var active = document.querySelector(".ui-row--active a[href]");
        if (active && !(t && /^(A|BUTTON)$/.test(t.tagName))) { e.preventDefault(); active.click(); }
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
      var label = b.hasAttribute("data-idle-label") ? b : b.querySelector("[data-idle-label]");
      if (label) {
        label.textContent = label.getAttribute("data-idle-label");
        label.removeAttribute("data-idle-label");
      }
    });
  });

  ready(function () {
    var form = document.querySelector("[data-search]");
    if (form) setupSearch(form);
    var counters = document.querySelector("[data-ml-counters]");
    if (counters) setupCounters(counters);
    setupShortcuts();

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

    // Validación en línea (M10-06): al SALIR de un campo del sistema de diseño se dice qué falta y cómo
    // arreglarlo, en castellano simple. Nunca antes de que la persona pase por el campo.
    function inlineMessage(input) {
      var v = input.validity;
      var name = ((input.labels && input.labels[0] && input.labels[0].textContent) || "este dato")
        .replace("*", "")
        .trim();
      if (v.valueMissing) return "Falta completar «" + name + "».";
      if (v.typeMismatch && input.type === "email") return "Revisá el email: falta la @ o el dominio. Ejemplo: nombre@empresa.com.";
      if (v.typeMismatch) return "Revisá «" + name + "»: el formato no es el esperado.";
      if (v.patternMismatch) return "Revisá «" + name + "»: " + (input.title || "el formato no es el esperado") + ".";
      if (v.tooShort) return "«" + name + "» es muy corto: tiene que tener al menos " + input.minLength + " caracteres.";
      if (v.rangeUnderflow) return "«" + name + "» tiene que ser " + input.min + " o más.";
      if (v.rangeOverflow) return "«" + name + "» no puede pasar de " + input.max + ".";
      return "Revisá «" + name + "».";
    }
    document.addEventListener("focusout", function (e) {
      var input = e.target;
      if (!input.matches || !input.matches(".ui-field input, .ui-field select, .ui-field textarea")) return;
      var field = input.closest(".ui-field");
      var old = field.querySelector("[data-inline-error]");
      if (input.checkValidity()) {
        if (old) old.remove();
        input.removeAttribute("aria-invalid");
        field.classList.remove("ui-field--error");
        return;
      }
      var p = old || document.createElement("p");
      p.className = "ui-error";
      p.setAttribute("data-inline-error", "");
      p.id = (input.id || "campo") + "-inline-error";
      p.textContent = inlineMessage(input);
      if (!old) field.appendChild(p);
      input.setAttribute("aria-invalid", "true");
      input.setAttribute("aria-describedby", p.id);
      field.classList.add("ui-field--error");
    });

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
          // «Enviando…» en el propio botón: se ve que el clic funcionó y no se puede apretar dos veces.
          var label = btn.querySelector("span") || btn;
          if (label.children.length === 0 && !btn.hasAttribute("data-keep-label")) {
            label.setAttribute("data-idle-label", label.textContent);
            label.textContent = "Enviando…";
          }
        }, 0);
      }
    });
  });
})();
