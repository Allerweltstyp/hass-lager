"use strict";
// Barcode-/QR-Scanner. Live-Kamera, wo erlaubt; sonst Foto aufnehmen und auswerten.
// Nutzt den eingebauten BarcodeDetector (Android/Chrome) und sonst ZXing (iOS u. a.).

const Scanner = (() => {
  const FORMATS = ["ean_13", "ean_8", "upc_a", "upc_e", "code_128", "code_39", "qr_code", "data_matrix"];
  let detectorPromise = null;
  let zxing = null;

  async function nativeDetector() {
    if (!("BarcodeDetector" in window)) return null;
    try {
      const supported = await BarcodeDetector.getSupportedFormats();
      const formats = FORMATS.filter((f) => supported.includes(f));
      return formats.includes("qr_code") && formats.includes("ean_13") ? new BarcodeDetector({ formats }) : null;
    } catch { return null; }
  }

  function zxingReader() {
    if (zxing || !window.ZXing) return zxing;
    const Z = window.ZXing;
    const hints = new Map();
    // EAN-8/UPC-E bewusst nicht: ZXing liest sie oft fälschlich aus Teilen eines EAN-13.
    hints.set(Z.DecodeHintType.POSSIBLE_FORMATS, [Z.BarcodeFormat.EAN_13,
      Z.BarcodeFormat.UPC_A, Z.BarcodeFormat.CODE_128, Z.BarcodeFormat.CODE_39,
      Z.BarcodeFormat.QR_CODE, Z.BarcodeFormat.DATA_MATRIX]);
    hints.set(Z.DecodeHintType.TRY_HARDER, true);
    zxing = new Z.MultiFormatReader();
    zxing.setHints(hints);
    return zxing;
  }

  async function decodeCanvas(canvas) {
    detectorPromise = detectorPromise || nativeDetector();
    const det = await detectorPromise;
    if (det) {
      const found = await det.detect(canvas).catch(() => []);
      if (found.length) return found[0].rawValue;
      return null;
    }
    const reader = zxingReader();
    if (!reader) return null;
    const Z = window.ZXing;
    try {
      const src = new Z.HTMLCanvasElementLuminanceSource(canvas);
      const res = reader.decodeWithState(new Z.BinaryBitmap(new Z.HybridBinarizer(src)));
      return res.getText();
    } catch { return null; } finally { reader.reset(); }
  }

  function drawScaled(source, w, h, maxSide) {
    const s = Math.min(1, maxSide / Math.max(w, h));
    const c = document.createElement("canvas");
    c.width = Math.round(w * s);
    c.height = Math.round(h * s);
    c.getContext("2d", { willReadFrequently: true }).drawImage(source, 0, 0, c.width, c.height);
    return c;
  }

  async function decodeImageFile(file) {
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      img.src = url;
      await img.decode();
      const w = img.naturalWidth, h = img.naturalHeight;
      // erst das ganze Bild in mehreren Größen, dann die Bildmitte (dort ist meist der Code)
      for (const size of [1400, 900, 2400]) {
        const code = await decodeCanvas(drawScaled(img, w, h, size));
        if (code) return code;
      }
      for (const frac of [0.6, 0.4]) {
        const cw = Math.round(w * frac), ch = Math.round(h * frac);
        const c = document.createElement("canvas");
        const s = Math.min(1, 1600 / Math.max(cw, ch));
        c.width = Math.round(cw * s); c.height = Math.round(ch * s);
        c.getContext("2d", { willReadFrequently: true }).drawImage(img, (w - cw) / 2, (h - ch) / 2, cw, ch, 0, 0, c.width, c.height);
        const code = await decodeCanvas(c);
        if (code) return code;
      }
      return null;
    } finally { URL.revokeObjectURL(url); }
  }

  // Öffnet den Scanner. Liefert den Code als String oder null (abgebrochen).
  function scan({ title = "Code scannen" } = {}) {
    return new Promise((resolve) => {
      const box = document.createElement("div");
      box.className = "scanner";
      box.innerHTML = `
        <div class="scan-top"><strong>${title}</strong><button class="btn ghost light" data-act="close">Schließen</button></div>
        <div class="scan-stage"><video playsinline muted></video><div class="scan-frame"></div>
          <p class="scan-msg">Kamera wird gestartet…</p></div>
        <div class="scan-bottom">
          <button class="btn soft" data-act="torch" hidden>💡 Licht</button>
          <label class="btn soft">📷 Foto aufnehmen<input type="file" accept="image/*" capture="environment" hidden></label>
          <button class="btn soft" data-act="type">⌨ Eintippen</button>
        </div>`;
      document.body.appendChild(box);
      document.body.classList.add("noscroll");
      const video = box.querySelector("video");
      const msg = box.querySelector(".scan-msg");
      let stream = null, done = false, timer = null, last = null;

      const finish = (code) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        if (stream) stream.getTracks().forEach((t) => t.stop());
        box.remove();
        document.body.classList.remove("noscroll");
        if (code && navigator.vibrate) navigator.vibrate(60);
        resolve(code ? String(code).trim() : null);
      };

      box.addEventListener("click", async (e) => {
        const act = e.target.closest("[data-act]")?.dataset.act;
        if (act === "close") finish(null);
        if (act === "type") {
          box.querySelector(".scan-bottom").innerHTML = `<form class="scan-type"><input inputmode="text"
            placeholder="Barcode oder L-/G-Code" autocomplete="off"><button class="btn">OK</button></form>`;
          const f = box.querySelector(".scan-type");
          f.querySelector("input").focus();
          f.onsubmit = (ev) => { ev.preventDefault(); finish(f.querySelector("input").value); };
          return;
        }
        if (act === "torch" && stream) {
          const track = stream.getVideoTracks()[0];
          const on = !box.dataset.torch;
          await track.applyConstraints({ advanced: [{ torch: on }] }).catch(() => {});
          box.dataset.torch = on ? "1" : "";
        }
      });
      box.querySelector("input[type=file]").onchange = async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        msg.textContent = "Foto wird ausgewertet…";
        const code = await decodeImageFile(file);
        if (code) finish(code);
        else msg.textContent = "Kein Code erkannt. Tipp: näher ran, scharf stellen, gutes Licht.";
      };

      const canvas = document.createElement("canvas");
      const loop = async () => {
        if (done) return;
        if (video.readyState >= 2 && video.videoWidth) {
          // mittleren Bereich auswerten: schneller und weniger Fehlgriffe
          const vw = video.videoWidth, vh = video.videoHeight;
          const cw = Math.round(vw * 0.8), ch = Math.round(vh * 0.6);
          const scale = Math.min(1, 960 / cw);
          canvas.width = Math.round(cw * scale);
          canvas.height = Math.round(ch * scale);
          canvas.getContext("2d", { willReadFrequently: true })
            .drawImage(video, (vw - cw) / 2, (vh - ch) / 2, cw, ch, 0, 0, canvas.width, canvas.height);
          const code = await decodeCanvas(canvas);
          // erst übernehmen, wenn zwei Bilder hintereinander denselben Code liefern (keine Fehllesungen)
          if (code && code === last) return finish(code);
          last = code;
        }
        timer = setTimeout(loop, 120);
      };

      (async () => {
        const allowed = !document.featurePolicy || document.featurePolicy.allowsFeature("camera");
        if (!navigator.mediaDevices?.getUserMedia || !window.isSecureContext || !allowed) {
          msg.textContent = "Live-Kamera ist hier nicht verfügbar. Nutze „Foto aufnehmen“.";
          box.classList.add("nocam");
          return;
        }
        try {
          stream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
            audio: false,
          });
        } catch (err) {
          msg.textContent = err.name === "NotAllowedError"
            ? "Kamerazugriff nicht erlaubt. Nutze „Foto aufnehmen“ oder erlaube die Kamera."
            : "Keine Kamera gefunden. Nutze „Foto aufnehmen“.";
          box.classList.add("nocam");
          return;
        }
        if (done) return stream.getTracks().forEach((t) => t.stop());
        video.srcObject = stream;
        await video.play().catch(() => {});
        msg.textContent = "Code in den Rahmen halten";
        const caps = stream.getVideoTracks()[0].getCapabilities?.() || {};
        if (caps.torch) box.querySelector("[data-act=torch]").hidden = false;
        loop();
      })();
    });
  }

  return { scan, decodeImageFile };
})();
