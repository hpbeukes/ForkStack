(function () {
  // Confirm dialogs for forms with data-confirm
  document.addEventListener('submit', function (e) {
    var msg = e.target.getAttribute('data-confirm');
    if (msg && !window.confirm(msg)) e.preventDefault();
  });

  // Tree: remember open/closed state and open the path to the current item
  var KEY = 'forkstack.tree';
  var state = {};
  try { state = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) {}
  var nodes = document.querySelectorAll('.tree details[data-node]');
  nodes.forEach(function (d) {
    if (state[d.dataset.node]) d.open = true;
    d.addEventListener('toggle', function () {
      state[d.dataset.node] = d.open;
      localStorage.setItem(KEY, JSON.stringify(state));
    });
  });
  var cur = document.body.dataset.node;
  var rec = document.body.dataset.recipe;
  var link = null;
  if (rec && cur) link = document.querySelector('.tree a[data-recipe-link="' + rec + '"][data-in-node="' + cur + '"]');
  if (!link && rec && !cur) link = document.querySelector('.tree a[data-recipe-link="' + rec + '"][data-in-node=""]');
  if (!link && cur) link = document.querySelector('.tree a[data-node-link="' + cur + '"]');
  if (link) {
    link.classList.add('current');
    for (var p = link.parentElement; p; p = p.parentElement) {
      if (p.tagName === 'DETAILS') p.open = true;
    }
  }

  // Import page: copy prompts to the clipboard
  document.querySelectorAll('button.copy').forEach(function (b) {
    b.addEventListener('click', function () {
      var ta = document.getElementById(b.dataset.copy);
      var done = function () {
        var old = b.textContent; b.textContent = 'Copied ✔';
        setTimeout(function () { b.textContent = old; }, 1500);
      };
      ta.focus(); ta.select();
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(ta.value).then(done, function () { document.execCommand('copy'); done(); });
      } else { document.execCommand('copy'); done(); }
    });
  });

  // Import preview: tick / untick a group
  document.querySelectorAll('[data-toggle-group]').forEach(function (b) {
    b.addEventListener('click', function () {
      var boxes = document.querySelectorAll('table[data-group="' + b.dataset.toggleGroup + '"] input[type=checkbox]');
      var any = Array.prototype.some.call(boxes, function (x) { return x.checked; });
      boxes.forEach(function (x) { x.checked = !any; });
    });
  });

  // Recipe form: add / remove ingredient+method groups
  var wrap = document.getElementById('sections');
  if (wrap) {
    var add = document.getElementById('add-section');
    add.addEventListener('click', function () {
      var tpl = wrap.querySelector('fieldset.section').cloneNode(true);
      tpl.querySelectorAll('input, textarea').forEach(function (el) { el.value = ''; });
      wrap.appendChild(tpl);
    });
    wrap.addEventListener('click', function (e) {
      if (!e.target.classList.contains('remove-section')) return;
      var all = wrap.querySelectorAll('fieldset.section');
      var fs = e.target.closest('fieldset');
      if (all.length > 1) fs.remove();
      else fs.querySelectorAll('input, textarea').forEach(function (el) { el.value = ''; });
    });
  }
})();
