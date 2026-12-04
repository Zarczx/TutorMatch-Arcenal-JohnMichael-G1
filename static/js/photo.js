/* Edit profile: check the chosen photo, show a square crop preview, shrink it to 512px before upload, show progress. */
(() => {
  const form = document.querySelector('[data-photo-form]');
  if (!form) return;
  const input = form.querySelector('input[type=file]');
  const preview = form.querySelector('[data-photo-preview]');
  const label = form.querySelector('[data-photo-label]');
  const err = form.querySelector('[data-photo-error]');
  const bar = form.querySelector('[data-photo-progress]');
  const remove = form.querySelector('[data-photo-remove]');
  const TYPES = ['image/jpeg', 'image/png', 'image/webp'];
  const MAX = 5 * 1024 * 1024, SIZE = 512;
  let ready = null; // the processed file, once a photo is chosen

  const showError = msg => { err.textContent = msg; err.hidden = !msg; };

  const crop = file => new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const side = Math.min(img.naturalWidth, img.naturalHeight);
      const sx = (img.naturalWidth - side) / 2, sy = (img.naturalHeight - side) / 2;
      const c = document.createElement('canvas');
      c.width = c.height = Math.min(SIZE, side);
      const ctx = c.getContext('2d');
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(img, sx, sy, side, side, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url);
      c.toBlob(b => (b ? resolve({ blob: b, dataUrl: c.toDataURL('image/jpeg', 0.85) }) : reject()), 'image/jpeg', 0.9);
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(); };
    img.src = url;
  });

  input.addEventListener('change', async () => {
    showError('');
    ready = null;
    const file = input.files[0];
    if (!file) return;
    if (!TYPES.includes(file.type)) { showError('Photo must be a JPG, PNG, or WebP image.'); input.value = ''; return; }
    if (file.size > MAX) { showError('Photo must be 5 MB or smaller.'); input.value = ''; return; }
    try {
      const { blob, dataUrl } = await crop(file);
      ready = new File([blob], file.name.replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' });
      const av = preview.querySelector('.avatar');
      av.querySelector('img')?.remove();
      const im = document.createElement('img');
      im.src = dataUrl; im.alt = 'Preview of your new photo';
      av.appendChild(im);
      preview.classList.add('cropped');
      label.textContent = 'Choose another';
      if (remove) remove.checked = false;
    } catch (e) {
      showError('This file isn’t a readable image. Try a different JPG, PNG, or WebP.');
      input.value = '';
    }
  });

  form.addEventListener('submit', e => {
    if (!ready || !window.FormData || !window.XMLHttpRequest) return; // no new photo: a normal submit is fine
    e.preventDefault();
    const data = new FormData(form);
    data.set(input.name, ready, ready.name);
    const xhr = new XMLHttpRequest();
    xhr.open('POST', form.action || location.href);
    bar.hidden = false;
    xhr.upload.addEventListener('progress', ev => {
      if (ev.lengthComputable) bar.style.setProperty('--p', `${Math.round((ev.loaded / ev.total) * 100)}%`);
    });
    xhr.addEventListener('load', () => {
      if (xhr.status < 400 && xhr.responseURL && !xhr.responseURL.includes('/profile/edit')) {
        location.assign(xhr.responseURL); // saved: go to the profile, which shows the new photo
      } else if (xhr.status < 400) {
        document.open(); document.write(xhr.responseText); document.close(); // show the field errors
      } else { fail(); }
    });
    xhr.addEventListener('error', fail);
    function fail() {
      bar.hidden = true;
      form.querySelector('.btn.is-loading')?.classList.remove('is-loading');
      showError('The upload didn’t finish. Check your connection and try again.');
    }
    xhr.send(data);
  });
})();
