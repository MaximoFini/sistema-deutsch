/* Escaneo de etiquetas QR: cámara (BarcodeDetector o jsQR), lector USB e ingreso manual. */
(function () {
  var app = document.getElementById("scan-app");
  if (!app) return;
  var $ = function (id) { return document.getElementById(id); };
  var video = $("cam"), canvas = $("cam-canvas"), msg = $("cam-msg"), input = $("code");
  var token = app.querySelector("input[name=csrfmiddlewaretoken]").value;
  var stream = null, detector = null, timer = null, last = "", lastAt = 0, busy = false;

  function show(data, error) {
    var box = $("result");
    box.hidden = false;
    if (!data || !data.found) {
      $("r-product").textContent = "Código no encontrado";
      $("r-attrs").textContent = error || "Esta etiqueta no corresponde a ninguna variante del sistema.";
      ["r-sku", "r-code", "r-state"].forEach(function (id) { $(id).textContent = ""; });
      $("r-photo").hidden = true;
      return;
    }
    $("r-product").textContent = data.product;
    $("r-attrs").textContent = data.attributes || "Sin variantes (producto único)";
    $("r-sku").textContent = "SKU " + data.sku;
    $("r-code").textContent = data.code;
    var photo = $("r-photo");
    photo.hidden = !data.photo_url;
    if (data.photo_url) photo.src = data.photo_url;
    var text = data.state_label;
    if (error) text = error;
    else if (data.active === false) text = "La variante está desactivada: esta etiqueta no corresponde a un producto activo.";
    else if (data.newly_verified) text = "Verificada ahora";
    else if (data.state === "verified") text = "Ya estaba verificada";
    $("r-state").textContent = text;
  }

  function progress(p) {
    if (p) $("progress").textContent = p.verified + " de " + p.total + " verificadas";
  }

  function handle(raw) {
    var code = (raw || "").trim().toUpperCase();
    if (!code || busy) return;
    var now = Date.now();
    if (code === last && now - lastAt < 3000) return;
    last = code; lastAt = now; busy = true;
    var verify = $("verify-on").checked;
    var ctl = window.AbortController ? new AbortController() : null;
    var abort = ctl ? setTimeout(function () { ctl.abort(); }, 10000) : null;
    var signal = ctl ? { signal: ctl.signal } : {};
    var req = verify
      ? fetch(app.dataset.verify, Object.assign({ method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": token, "Content-Type": "application/json" }, body: JSON.stringify({ code: code }) }, signal))
      : fetch(app.dataset.resolve + "?code=" + encodeURIComponent(code), Object.assign({ credentials: "same-origin" }, signal));
    req.then(function (r) { return r.json().then(function (d) { return { status: r.status, data: d }; }); })
      .then(function (res) {
        if (res.status === 409) show(res.data, res.data.error);
        else show(res.data);
        progress(res.data.progress);
      })
      .catch(function () { show(null, "No se pudo consultar el sistema. Revisá la conexión o volvé a iniciar sesión."); })
      .then(function () { if (abort) clearTimeout(abort); busy = false; });
  }

  $("manual").addEventListener("submit", function (e) {
    e.preventDefault();
    last = "";
    handle(input.value);
    input.select();
  });

  function loop() {
    if (!stream) return;
    if (video.readyState >= 2) {
      if (detector) {
        detector.detect(video).then(function (found) { if (found.length) handle(found[0].rawValue); }).catch(function () {});
      } else if (window.jsQR) {
        var w = video.videoWidth, h = video.videoHeight;
        canvas.width = w; canvas.height = h;
        var ctx = canvas.getContext("2d", { willReadFrequently: true });
        ctx.drawImage(video, 0, 0, w, h);
        var res = window.jsQR(ctx.getImageData(0, 0, w, h).data, w, h);
        if (res) handle(res.data);
      }
    }
    timer = setTimeout(loop, 200);
  }

  function loadLib() {
    return new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = app.dataset.lib; s.onload = resolve; s.onerror = reject;
      document.head.appendChild(s);
    });
  }

  function stop() {
    if (timer) clearTimeout(timer);
    if (stream) stream.getTracks().forEach(function (t) { t.stop(); });
    stream = null; video.hidden = true;
    $("cam-stop").hidden = true; $("cam-start").hidden = false;
  }

  $("cam-stop").addEventListener("click", stop);
  $("cam-start").addEventListener("click", function () {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      msg.textContent = "Este navegador o esta dirección no permite usar la cámara (hace falta HTTPS). Podés escribir el código o usar un lector USB.";
      return;
    }
    var prepare = "BarcodeDetector" in window
      ? Promise.resolve().then(function () { detector = new window.BarcodeDetector({ formats: ["qr_code"] }); })
      : loadLib().catch(function () { throw new Error("lib"); });
    prepare.then(function () { return navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }); })
      .then(function (s) {
        stream = s; video.srcObject = s; video.hidden = false; video.play();
        $("cam-start").hidden = true; $("cam-stop").hidden = false;
        msg.textContent = "Apuntá al QR de la etiqueta.";
        loop();
      })
      .catch(function (err) {
        msg.textContent = err && err.message === "lib"
          ? "Este navegador no puede leer QR con la cámara. Escribí el código o usá un lector USB."
          : "No se pudo abrir la cámara (¿diste el permiso?). Podés escribir el código a mano.";
      });
  });
  window.addEventListener("pagehide", stop);
})();
