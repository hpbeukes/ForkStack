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
