// Photo forms: shrink the photo on the phone before sending (faster on
// mobile data), then send the form as soon as a photo is taken or chosen.
(function () {
  var MAX = 1024;
  function shrink(file) {
    return new Promise(function (resolve) {
      if (!/^image\//.test(file.type) || !window.createImageBitmap) return resolve(file);
      createImageBitmap(file, { imageOrientation: 'from-image' }).then(function (bmp) {
        var s = Math.min(1, MAX / Math.max(bmp.width, bmp.height));
        var c = document.createElement('canvas');
        c.width = Math.round(bmp.width * s); c.height = Math.round(bmp.height * s);
        c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
        c.toBlob(function (b) {
          resolve(b ? new File([b], (file.name || 'photo').replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' }) : file);
        }, 'image/jpeg', 0.85);
      }).catch(function () { resolve(file); });
    });
  }
  document.querySelectorAll('form[data-photo-form]').forEach(function (form) {
    form.querySelectorAll('input[type=file]').forEach(function (input) {
      input.addEventListener('change', async function () {
        if (!input.files || !input.files.length) return;
        // Only send the input that was used
        form.querySelectorAll('input[type=file]').forEach(function (o) { if (o !== input) o.disabled = true; });
        document.body.classList.add('busy');
        try {
          var dt = new DataTransfer();
          for (var f of Array.from(input.files).slice(0, 10)) dt.items.add(await shrink(f));
          input.files = dt.files;
        } catch (e) { /* older browsers: send the original photo */ }
        form.submit();
      });
    });
  });
})();
