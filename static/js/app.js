/* SaleNest front-end helpers. Every feature also works without JavaScript,
   except copy/share, which need the browser APIs. */
(function () {
  'use strict';
  var body = document.body;
  var csrf = document.querySelector('meta[name="csrf-token"]').content;
  var toastEl = document.querySelector('[data-toast]');
  var toastTimer;

  function toast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.hidden = true; }, 2500);
  }

  /* Mobile menu */
  var menuBtn = document.querySelector('[data-menu-toggle]');
  var nav = document.getElementById('site-nav');
  if (menuBtn && nav) {
    menuBtn.addEventListener('click', function () {
      var open = nav.classList.toggle('open');
      menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }

  /* Dark mode: data-theme="dark" on <html>, remembered in localStorage */
  var themeBtn = document.querySelector('[data-theme-toggle]');
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      var root = document.documentElement;
      var dark = root.getAttribute('data-theme') !== 'dark';
      if (dark) root.setAttribute('data-theme', 'dark'); else root.removeAttribute('data-theme');
      localStorage.setItem('sn-theme', dark ? 'dark' : 'light');
    });
  }

  /* Sort / per-page selects submit on change */
  document.querySelectorAll('[data-autosubmit] select').forEach(function (sel) {
    sel.addEventListener('change', function () { sel.form.submit(); });
  });

  /* Price range is only usable once a currency is chosen */
  var currency = document.getElementById('f-currency');
  if (currency) {
    var sync = function () {
      document.querySelectorAll('[data-needs-currency]').forEach(function (input) {
        input.disabled = !currency.value;
        if (!currency.value) input.value = '';
      });
    };
    currency.addEventListener('change', sync);
  }

  /* Filters panel: open by default on wide screens */
  var filters = document.querySelector('[data-filters]');
  if (filters && window.matchMedia('(min-width: 900px)').matches) filters.open = true;

  /* Reveal a contact method only after a click (value is not in the HTML before) */
  document.querySelectorAll('form[data-reveal]').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var btn = form.querySelector('button');
      if (btn) btn.disabled = true;
      fetch(form.action, {
        method: 'POST',
        headers: { 'Accept': 'application/json', 'X-CSRFToken': csrf },
        credentials: 'same-origin'
      }).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      }).then(function (data) {
        var a = document.createElement('a');
        a.className = 'btn btn-outline btn-block revealed';
        a.href = data.href;
        a.textContent = data.value;
        a.dir = 'ltr';
        if (form.dataset.reveal === 'social') { a.target = '_blank'; a.rel = 'noopener nofollow ugc'; }
        form.replaceChildren(a);
        a.focus();
      }).catch(function () {
        if (btn) btn.disabled = false;
        toast(body.dataset.errNetwork || 'Error');
      });
    });
  });

  /* Copy link and native share */
  document.querySelectorAll('[data-copy]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var text = btn.dataset.copy;
      var done = function () { toast(body.dataset.copied || 'Copied'); };
      if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, function () { window.prompt('', text); });
      else window.prompt('', text);
    });
  });
  document.querySelectorAll('[data-share]').forEach(function (btn) {
    if (!navigator.share) return;
    btn.hidden = false;
    btn.addEventListener('click', function () {
      navigator.share({ title: btn.dataset.title, url: btn.dataset.url }).catch(function () {});
    });
  });

  /* Product gallery thumbnails */
  var mainImg = document.getElementById('gallery-main-img');
  document.querySelectorAll('.thumb-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      if (!mainImg) return;
      mainImg.src = btn.dataset.full;
      document.querySelectorAll('.thumb-btn').forEach(function (b) {
        b.classList.toggle('active', b === btn);
        b.setAttribute('aria-pressed', b === btn ? 'true' : 'false');
      });
    });
  });

  /* A photo that fails to load is replaced by a neutral placeholder
     (no inline onerror, so the Content-Security-Policy can forbid inline code). */
  function imageFailed(img) {
    var box = img.closest(img.dataset.fallback);
    if (box) box.classList.add('img-failed');
    img.remove();
  }
  document.addEventListener('error', function (e) {
    var img = e.target;
    if (img && img.tagName === 'IMG' && img.dataset.fallback) imageFailed(img);
  }, true);
  document.querySelectorAll('img[data-fallback]').forEach(function (img) {
    if (img.complete && img.naturalWidth === 0) imageFailed(img);
  });

  /* Photo previews in the product form (selection order = display order) */
  var photos = document.getElementById('photos');
  var previews = document.querySelector('[data-previews]');
  if (photos && previews) {
    var fileStatus = document.querySelector('[data-file-status]');
    photos.addEventListener('change', function () {
      previews.replaceChildren();
      if (fileStatus) {
        fileStatus.textContent = photos.files.length
          ? fileStatus.dataset.chosen.replace('{n}', photos.files.length)
          : fileStatus.dataset.none;
      }
      var max = parseInt(photos.dataset.max || '4', 10);
      var files = Array.prototype.slice.call(photos.files);
      files.forEach(function (file, i) {
        var li = document.createElement('li');
        var img = document.createElement('img');
        img.alt = '';
        img.src = URL.createObjectURL(file);
        li.appendChild(img);
        var cap = document.createElement('span');
        cap.textContent = (i + 1) + '. ' + file.name;
        li.appendChild(cap);
        if (i >= max || file.size > 5 * 1024 * 1024 || !/^image\/(jpeg|png|webp)$/.test(file.type)) {
          li.style.opacity = '.5';
          cap.style.color = 'var(--error)';
          cap.textContent = '⚠ ' + cap.textContent;
        }
        previews.appendChild(li);
      });
    });
  }

  /* Profile photo preview */
  var avatarInput = document.getElementById('avatar');
  var avatarPreview = document.querySelector('[data-avatar-preview] .avatar');
  if (avatarInput && avatarPreview) {
    avatarInput.addEventListener('change', function () {
      var file = avatarInput.files[0];
      if (!file) return;
      var img = document.createElement('img');
      img.alt = '';
      img.src = URL.createObjectURL(file);
      avatarPreview.replaceChildren(img);
    });
  }

  /* Confirm destructive forms */
  document.querySelectorAll('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      if (!window.confirm(form.dataset.confirm)) e.preventDefault();
    });
  });
})();
