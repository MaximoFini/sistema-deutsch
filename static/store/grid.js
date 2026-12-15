// Grilla talle × color de la tienda mayorista: limita al disponible y suma unidades y subtotal al
// instante. Sin framework; el servidor vuelve a validar todo al guardar.
(function () {
  "use strict";
  var money = new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", minimumFractionDigits: 2 });

  function setup(form) {
    var inputs = Array.prototype.slice.call(form.querySelectorAll("input.st-qty:not([disabled])"));
    var units = form.querySelector("[data-grid-units]");
    var subtotal = form.querySelector("[data-grid-subtotal]");
    var warning = form.querySelector("[data-grid-warning]");

    function recalc() {
      var u = 0, s = 0;
      inputs.forEach(function (input) {
        var q = parseInt(input.value, 10);
        if (!isNaN(q) && q > 0) {
          u += q;
          s += q * parseFloat(input.dataset.price || "0");
        }
        input.classList.toggle("has-value", !isNaN(q) && q > 0);
      });
      if (units) units.textContent = u === 1 ? "1 unidad" : u + " unidades";
      if (subtotal) subtotal.textContent = money.format(s);
    }

    function clamp(input) {
      var max = parseInt(input.getAttribute("max"), 10);
      var raw = input.value.replace(/[^0-9]/g, "");
      if (raw !== input.value) input.value = raw;
      var q = parseInt(raw, 10);
      if (!isNaN(max) && q > max) {
        input.value = String(max);
        if (warning) warning.textContent = "Solo podés pedir hasta " + max + " de ese talle y color.";
        input.setAttribute("aria-invalid", "true");
      } else {
        if (warning) warning.textContent = "";
        input.removeAttribute("aria-invalid");
      }
    }

    inputs.forEach(function (input) {
      input.addEventListener("input", function () { clamp(input); recalc(); });
      input.addEventListener("focus", function () { input.select(); });
    });
    recalc();
  }

  document.querySelectorAll("form[data-grid-form]").forEach(setup);

  // Filtro del catálogo: la subcategoría solo ofrece las de la categoría elegida.
  (function () {
    var cat = document.querySelector("[data-cat-select]");
    var sub = document.querySelector("[data-sub-select]");
    if (!cat || !sub) return;
    function sync() {
      Array.prototype.forEach.call(sub.querySelectorAll("optgroup"), function (g) {
        var show = !cat.value || g.dataset.parent === cat.value;
        g.hidden = !show;
        g.disabled = !show;
      });
      if (sub.selectedOptions[0] && sub.selectedOptions[0].disabled) sub.value = "";
    }
    cat.addEventListener("change", sync);
    sync();
    // Al elegir una opción se aplica el filtro sin tener que apretar «Aplicar».
    var form = cat.form;
    if (form) form.querySelectorAll("select").forEach(function (s) {
      s.addEventListener("change", function () { form.submit(); });
    });
  })();

  // Compra rápida de la tarjeta del catálogo: botones de talle/color, − / + con el máximo de la variante elegida.
  document.querySelectorAll("form[data-quick-form]").forEach(function (form) {
    var input = form.querySelector(".st-stepper-input");
    var hidden = form.querySelector("[data-quick-variant]");
    var help = form.querySelector("[data-quick-help]");
    var data = form.querySelector('script[type="application/json"]');
    var rows = data ? JSON.parse(data.textContent) : [];
    var groups = Array.prototype.slice.call(form.querySelectorAll("[data-chip-group]"));
    var selected = {};
    var max = parseInt(input.getAttribute("max"), 10);

    function valueOf(row, key) { return key === "label" ? row.label : row[key]; }
    function matches(row, except) {
      return groups.every(function (g) {
        var key = g.dataset.chipGroup;
        return key === except || !selected[key] || valueOf(row, key) === selected[key];
      });
    }
    function setHelp(text, error) {
      if (!help) return;
      help.textContent = text;
      help.classList.toggle("is-error", !!error);
    }
    function missingText() {
      var names = groups.filter(function (g) { return !selected[g.dataset.chipGroup]; })
        .map(function (g) { return g.querySelector("legend").textContent.toLowerCase(); });
      return "Elegí " + names.join(" y ") + ".";
    }
    function fix() {
      var q = parseInt(input.value, 10);
      if (isNaN(q) || q < 1) q = 1;
      if (!isNaN(max) && q > max) q = max;
      input.value = String(q);
    }
    function refresh() {
      groups.forEach(function (g) {
        var key = g.dataset.chipGroup;
        g.querySelectorAll(".st-chip").forEach(function (chip) {
          var ok = rows.some(function (r) { return r.max > 0 && valueOf(r, key) === chip.dataset.value && matches(r, key); });
          chip.disabled = !ok;
          if (!ok && selected[key] === chip.dataset.value) delete selected[key];
          chip.setAttribute("aria-pressed", selected[key] === chip.dataset.value ? "true" : "false");
        });
        g.classList.remove("st-chips-missing");
      });
      // Si en un grupo solo queda una opción posible, se elige sola.
      groups.forEach(function (g) {
        var key = g.dataset.chipGroup;
        var open = g.querySelectorAll(".st-chip:not(:disabled)");
        if (!selected[key] && open.length === 1) {
          selected[key] = open[0].dataset.value;
          open[0].setAttribute("aria-pressed", "true");
        }
      });
      var done = groups.every(function (g) { return selected[g.dataset.chipGroup]; });
      var row = done ? rows.filter(function (r) { return r.max > 0 && matches(r); })[0] : null;
      if (groups.length === 0) row = rows[0];
      if (row) {
        hidden.value = String(row.pk);
        max = row.max;
        input.setAttribute("max", String(max));
        setHelp((row.in_cart ? "Ya tenés " + row.in_cart + " en el carrito · " : "") + (max === 1 ? "Última unidad disponible" : "Máx. " + max));
      } else {
        hidden.value = "";
        setHelp(groups.length ? missingText() : "");
      }
      fix();
    }

    groups.forEach(function (g) {
      g.querySelectorAll(".st-chip").forEach(function (chip) {
        chip.addEventListener("click", function () {
          var key = g.dataset.chipGroup;
          if (selected[key] === chip.dataset.value) delete selected[key]; else selected[key] = chip.dataset.value;
          refresh();
        });
      });
    });
    form.querySelectorAll("[data-step]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        input.value = String((parseInt(input.value, 10) || 1) + parseInt(btn.dataset.step, 10));
        fix();
      });
    });
    input.addEventListener("change", fix);
    form.addEventListener("submit", function (event) {
      if (!hidden.value) {
        event.preventDefault();
        groups.forEach(function (g) { g.classList.toggle("st-chips-missing", !selected[g.dataset.chipGroup]); });
        setHelp(missingText(), true);
        return;
      }
      fix();
    });
    refresh();
  });
})();
