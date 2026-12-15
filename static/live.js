// Live camera recognition: about twice a second, send the middle of the
// camera picture to the server and show the closest products. Staff tap the
// right one to confirm. Live camera needs https (or localhost).
(function () {
  var box = document.getElementById('live');
  if (!box) return;
  var video = document.getElementById('liveVideo');
  var msg = document.getElementById('liveMsg');
  var list = document.getElementById('liveList');
  var pick = document.getElementById('livePick');
  var url = document.body.dataset.liveUrl;
  var csrf = pick.querySelector('[name=csrf]').value;
  var canvas = document.createElement('canvas');
  canvas.width = canvas.height = 448;
  var stream = null, timer = null, busy = false, lastShot = '', topId = null, same = 0, buzzed = false;

  function say(text) { msg.textContent = text; }

  async function open() {
    box.hidden = false;
    list.innerHTML = '';
    topId = null; same = 0; buzzed = false;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      say('กล้องสดใช้ได้เฉพาะเว็บที่เป็น https กด ถ่ายรูปแทน');
      return;
    }
    say('เล็งกล้องไปที่สินค้า ให้ชิ้นงานอยู่ในกรอบ');
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false
      });
      video.srcObject = stream;
      await video.play();
      timer = setInterval(tick, 500);
    } catch (e) {
      say('เปิดกล้องไม่ได้ กรุณาอนุญาตการใช้กล้อง หรือกด ถ่ายรูปแทน');
    }
  }

  function close() {
    clearInterval(timer); timer = null;
    if (stream) stream.getTracks().forEach(function (t) { t.stop(); });
    stream = null;
    video.srcObject = null;
    box.hidden = true;
  }

  function tick() {
    if (busy || !video.videoWidth || document.hidden) return;
    // The square in the middle of the picture (the frame staff see on screen)
    var w = video.videoWidth, h = video.videoHeight, s = Math.min(w, h) * 0.8;
    canvas.getContext('2d').drawImage(video, (w - s) / 2, (h - s) / 2, s, s, 0, 0, 448, 448);
    var shot = canvas.toDataURL('image/jpeg', 0.8);
    busy = true;
    canvas.toBlob(async function (blob) {
      try {
        var fd = new FormData();
        fd.append('csrf', csrf);
        fd.append('frame', blob, 'frame.jpg');
        var res = await fetch(url, { method: 'POST', body: fd, credentials: 'same-origin' });
        var data = await res.json();
        if (timer && data.ok) { lastShot = shot; show(data.matches); }
      } catch (e) {
        say('เชื่อมต่อไม่ได้ หรือหมดเวลาเข้าสู่ระบบ ลองปิดแล้วเปิดใหม่');
      } finally { busy = false; }
    }, 'image/jpeg', 0.8);
  }

  function show(matches) {
    if (!matches.length) {
      say('ยังไม่มีรูปสินค้าในระบบ เปิดหน้าสินค้าแล้วกด ถ่ายรูปสอนระบบ ก่อน');
      list.innerHTML = '';
      return;
    }
    var top = matches[0];
    same = top.id === topId ? same + 1 : 1;
    topId = top.id;
    var sure = top.similarity >= 0.8 && same >= 3;
    if (sure && !buzzed && navigator.vibrate) { navigator.vibrate(60); buzzed = true; }
    if (!sure) buzzed = false;
    say(sure ? 'เจอแล้ว แตะเพื่อยืนยัน' : 'เล็งกล้องไปที่สินค้า แตะสินค้าที่ถูกต้อง');
    list.innerHTML = '';
    matches.forEach(function (m, i) {
      var b = document.createElement('button');
      b.type = 'submit'; b.name = 'pid'; b.value = m.id;
      var cls = m.similarity >= 0.8 ? 'good' : (m.similarity >= 0.65 ? 'mid' : 'weak');
      b.className = 'livematch' + (i === 0 && sure ? ' sure' : '');
      var name = document.createElement('strong'); name.textContent = m.name;
      var meta = document.createElement('small');
      meta.textContent = [m.barcode, m.location ? 'ชั้น ' + m.location : ''].filter(Boolean).join(' · ');
      var left = document.createElement('span'); left.append(name, meta);
      var score = document.createElement('span'); score.className = 'score ' + cls;
      score.textContent = m.label;
      var pct = document.createElement('small'); pct.textContent = Math.max(0, Math.round(m.similarity * 100)) + '%';
      score.append(pct);
      b.append(left, score);
      list.append(b);
    });
  }

  pick.addEventListener('submit', function () {
    pick.querySelector('[name=shot]').value = lastShot.split(',')[1] || '';
    clearInterval(timer); timer = null;
  });
  document.querySelectorAll('[data-live]').forEach(function (b) { b.addEventListener('click', open); });
  document.getElementById('liveClose').addEventListener('click', close);
  window.addEventListener('pagehide', close);
})();
