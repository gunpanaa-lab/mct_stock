// Live camera barcode scanning. Phones only run JavaScript in the browser,
// so this small file reads the barcode and hands it to the Python server.
// The barcode library (360 KB) loads only when the camera is first opened.
(function () {
  var cam = document.getElementById('cam');
  if (!cam) return;
  var msg = document.getElementById('camMsg');
  var zoom = document.getElementById('camZoom');
  var torch = document.getElementById('camTorch');
  var scanner = null, loading = null, torchOn = false;
  function go(code) { location.href = (document.body.dataset.scanUrl || '/find?code=') + encodeURIComponent(code); }

  function lib() {
    return loading = loading || new Promise(function (ok, bad) {
      var s = document.createElement('script');
      s.src = document.body.dataset.qrLib;
      s.onload = ok;
      s.onerror = function () { loading = null; bad(); };
      document.head.appendChild(s);
    });
  }

  // Only the kinds of barcode the shop uses: fewer kinds = faster, fewer misreads
  function reader() {
    var F = Html5QrcodeSupportedFormats;
    return new Html5Qrcode('reader', {
      verbose: false,
      formatsToSupport: [F.EAN_13, F.EAN_8, F.UPC_A, F.UPC_E, F.CODE_128, F.CODE_39, F.CODE_93, F.ITF, F.QR_CODE]
    });
  }

  async function open() {
    cam.hidden = false;
    zoom.hidden = torch.hidden = true;
    msg.textContent = 'กำลังเปิดกล้อง...';
    try {
      await lib();
      scanner = scanner || reader();
      await scanner.start(
        { facingMode: 'environment' },
        {
          fps: 15,
          disableFlip: true,
          // Wide, short box: 1D barcodes are wide, so they can stay small (far away) and still fit
          qrbox: function (w, h) { return { width: Math.floor(w * 0.92), height: Math.max(80, Math.floor(Math.min(h * 0.4, w * 0.45))) }; },
          // Full HD instead of the default 640x480: more pixels per bar, so barcodes read from farther away
          videoConstraints: {
            facingMode: 'environment',
            width: { ideal: 1920 }, height: { ideal: 1080 },
            advanced: [{ focusMode: 'continuous' }]
          }
        },
        async function (text) {
          if (navigator.vibrate) navigator.vibrate(80);
          await close();
          go(text);
        },
        function () {}
      );
      msg.textContent = 'เล็งกล้องไปที่บาร์โค้ด ถ้าอยู่ไกลให้เลื่อนซูม';
      extras();
    } catch (e) {
      msg.textContent = 'เปิดกล้องไม่ได้ กรุณาอนุญาตการใช้กล้อง หรือกด ถ่ายรูปแทน';
    }
  }

  // Zoom slider and flashlight, only on phones whose camera allows them
  function extras() {
    var caps = {};
    try { caps = scanner.getRunningTrackCapabilities() || {}; } catch (e) {}
    if (caps.zoom && caps.zoom.max > caps.zoom.min) {
      zoom.min = caps.zoom.min;
      zoom.max = Math.min(caps.zoom.max, 8);
      zoom.step = caps.zoom.step || 0.1;
      zoom.value = caps.zoom.min;
      zoom.hidden = false;
    }
    torchOn = false;
    torch.classList.remove('on');
    torch.hidden = !caps.torch;
  }
  zoom.addEventListener('input', function () {
    scanner.applyVideoConstraints({ advanced: [{ zoom: Number(zoom.value) }] }).catch(function () {});
  });
  torch.addEventListener('click', function () {
    torchOn = !torchOn;
    torch.classList.toggle('on', torchOn);
    scanner.applyVideoConstraints({ advanced: [{ torch: torchOn }] }).catch(function () {});
  });

  async function close() {
    try { if (scanner && scanner.isScanning) await scanner.stop(); } catch (e) {}
    cam.hidden = true;
  }

  document.querySelectorAll('[data-scan]').forEach(function (b) { b.addEventListener('click', open); });
  document.getElementById('camClose').addEventListener('click', close);
  document.getElementById('photo').addEventListener('change', async function (e) {
    var file = e.target.files && e.target.files[0];
    e.target.value = '';
    if (!file) return;
    await close();
    try { await lib(); go(await reader().scanFile(file, false)); }
    catch (err) { alert('อ่านบาร์โค้ดไม่ได้ ถ่ายให้ใกล้ขึ้นในที่สว่างแล้วลองใหม่ หรือพิมพ์เลขแทน'); }
  });
  // Opened from the "scan next" button: start the camera straight away
  if (location.hash === '#scan') { history.replaceState(null, '', location.pathname + location.search); open(); }
})();
