// Live camera barcode scanning. Phones only run JavaScript in the browser,
// so this small file reads the barcode and hands it to the Python server.
(function () {
  var cam = document.getElementById('cam');
  if (!cam) return;
  var msg = document.getElementById('camMsg');
  var scanner = null;
  function go(code) { location.href = (document.body.dataset.scanUrl || '/find?code=') + encodeURIComponent(code); }

  async function open() {
    cam.hidden = false;
    msg.textContent = 'เล็งกล้องไปที่บาร์โค้ด';
    try {
      scanner = scanner || new Html5Qrcode('reader', { verbose: false });
      await scanner.start(
        { facingMode: 'environment' },
        { fps: 10, qrbox: function (w, h) { return { width: Math.floor(w * 0.85), height: Math.floor(Math.min(h * 0.45, w * 0.5)) }; } },
        async function (text) {
          if (navigator.vibrate) navigator.vibrate(80);
          await close();
          go(text);
        },
        function () {}
      );
    } catch (e) {
      msg.textContent = 'เปิดกล้องไม่ได้ กรุณาอนุญาตการใช้กล้อง หรือกด ถ่ายรูปแทน';
    }
  }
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
    try { go(await new Html5Qrcode('reader', { verbose: false }).scanFile(file, false)); }
    catch (err) { alert('อ่านบาร์โค้ดไม่ได้ ถ่ายให้ใกล้ขึ้นในที่สว่างแล้วลองใหม่ หรือพิมพ์เลขแทน'); }
  });
  // Opened from the "scan next" button: start the camera straight away
  if (location.hash === '#scan') { history.replaceState(null, '', location.pathname + location.search); open(); }
})();
