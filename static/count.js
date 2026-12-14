// Stock-count checklist: save counts without reloading, and save the list as an image.
(function () {
  var panel = document.querySelector('[data-count]');
  if (!panel) return;
  var csrf = panel.dataset.csrf;
  var timers = {};

  function total() {
    var t = 0;
    document.querySelectorAll('#items input[name=counted]').forEach(function (i) { t += Math.max(0, parseInt(i.value, 10) || 0); });
    document.getElementById('total').textContent = t;
    document.getElementById('sheetTotal').textContent = t;
  }

  function save(form) {
    var row = form.closest('.item');
    var input = form.querySelector('input[name=counted]');
    var id = row.dataset.item;
    var cell = document.querySelector('[data-sheet="' + id + '"]');
    if (cell) cell.textContent = input.value;
    total();
    clearTimeout(timers[id]);
    timers[id] = setTimeout(function () {
      var body = new FormData();
      body.append('csrf', csrf);
      body.append('counted', input.value);
      fetch(form.action, { method: 'POST', body: body, headers: { Accept: 'application/json' }, credentials: 'same-origin' })
        .then(function (r) { return r.json().catch(function () { return { ok: false }; }); })
        .then(function (res) {
          if (!res.ok) { alert(res.error || 'บันทึกไม่สำเร็จ ลองใหม่'); return; }
          row.classList.add('saved');
          setTimeout(function () { row.classList.remove('saved'); }, 800);
        })
        .catch(function () { alert('บันทึกไม่สำเร็จ ตรวจสอบอินเทอร์เน็ต'); });
    }, 400);
  }

  document.getElementById('items').addEventListener('click', function (e) {
    var b = e.target.closest('[data-step]');
    if (!b) return;
    var input = b.form.querySelector('input[name=counted]');
    input.value = Math.max(0, (parseInt(input.value, 10) || 0) + parseInt(b.dataset.step, 10));
    save(b.form);
  });
  document.getElementById('items').addEventListener('input', function (e) {
    if (e.target.name === 'counted' && e.target.value !== '') save(e.target.form);
  });
  document.getElementById('items').addEventListener('submit', function (e) {
    var btn = e.submitter;
    if (btn && btn.name === 'remove' && !confirm('ลบสินค้านี้ออกจากรายการ?')) e.preventDefault();
    if (!btn || btn.name !== 'remove') { e.preventDefault(); save(e.target); }
  });

  var saveImg = document.getElementById('saveImg');
  saveImg.addEventListener('click', function () {
    var sheet = document.getElementById('sheet');
    saveImg.disabled = true;
    window.htmlToImage.toPng(sheet, { pixelRatio: 2, backgroundColor: '#ffffff', skipFonts: true,
      style: { position: 'static', left: '0' } })
      .then(function (url) {
        var a = document.createElement('a');
        a.href = url;
        a.download = (document.querySelector('#sheet h2').textContent.trim() || 'stock-count').replace(/[\\/:*?"<>|]/g, '-') + '.png';
        document.body.appendChild(a); a.click(); a.remove();
      })
      .catch(function () { alert('บันทึกรูปไม่สำเร็จ ลองใหม่ หรือใช้ปุ่มดาวน์โหลด Excel'); })
      .finally(function () { saveImg.disabled = false; });
  });
})();
