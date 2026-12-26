/* Smoke test harness injected into a copy of index.html by src/smoke.py.
   It drives the page through a scripted session and writes the results into
   <pre id="testout">, which --dump-dom then hands back to Python. */
(function () {
  var out = document.createElement('pre');
  out.id = 'testout';
  out.style.display = 'none';
  document.body.appendChild(out);

  var log = [];
  var errors = [];
  window.addEventListener('error', function (event) { errors.push(String(event.message)); });
  window.addEventListener('unhandledrejection', function (event) { errors.push('rejection: ' + event.reason); });

  function check(name, condition, extra) {
    log.push((condition ? 'ok   ' : 'FAIL ') + name + (extra !== undefined ? ' :: ' + extra : ''));
  }
  function q(selector) { return document.querySelector(selector); }
  function qa(selector) { return Array.prototype.slice.call(document.querySelectorAll(selector)); }
  function flush() {
    out.textContent = log.join('\n') + '\nerrors: ' + JSON.stringify(errors);
    document.title = 'SMOKE-DONE';
  }
  function wait(ms) { return new Promise(function (resolve) { setTimeout(resolve, ms); }); }

  (async function run() {
    try {
      var items = qa('#list .item[data-code]');
      check('initial list renders', items.length > 0, items.length + ' rows');
      check('summary shows a count', /[0-9]/.test(q('#summary').textContent), q('#summary').textContent.slice(0, 90));
      check('histogram has 15 bars', qa('#hist i').length === 15);
      check('zone chips', qa('#zoneChips [data-facet="zones"]').length === 4, qa('#zoneChips .chip').length);
      check('tag chips', qa('#tagChips .chip').length === 10);
      check('cluster chips', qa('#clusterChips .chip').length === 14);

      items[0].click();
      check('drawer opens on row click', q('#drawer').classList.contains('open'));
      check('drawer title filled', q('#dTitle').textContent.length > 3, q('#dTitle').textContent);
      check('drawer has six KPIs', q('#dBody').querySelectorAll('.kpi').length === 6);
      check('drawer shows tasks or a note', !!q('#dBody table.tasks, #dBody .note-line'));
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
      check('escape closes the drawer', !q('#drawer').classList.contains('open'));

      q('#langRu').click();
      check('language switches to ru', document.documentElement.lang === 'ru');
      check('russian occupation title', /[А-Яа-я]/.test(q('#list .item-title').textContent), q('#list .item-title').textContent);
      check('russian page heading', /[А-Яа-я]/.test(q('.topbar h1').textContent), q('.topbar h1').textContent);
      q('#langEn').click();

      q('[data-view="g4"]').click();
      var groups = qa('#list .item[data-group]');
      check('4-digit group view renders', groups.length > 0, groups.length + ' groups');
      groups[0].click();
      var drilled = qa('#list .item[data-code]').length;
      check('group drill-down shows occupations', drilled > 0 && !!q('#clearGroup'), drilled + ' rows');
      q('#clearGroup').click();
      q('[data-view="occ"]').click();
      check('back to the full occupation list', qa('#list .item[data-code]').length === items.length);

      var search = q('#search');
      search.value = 'nurse';
      search.dispatchEvent(new Event('input'));
      await wait(500);
      var found = qa('#list .item[data-code]').length;
      check('search filters the list', found > 0 && found < 60, found + ' rows');
      search.value = '';
      search.dispatchEvent(new Event('input'));
      await wait(500);

      var before = parseInt(q('#summary b').textContent, 10) || 0;
      q('#tagChips .chip').click();
      var afterTag = parseInt(q('#summary b').textContent, 10) || 0;
      check('tag chip filters the list', afterTag > 0 && afterTag < before, before + ' -> ' + afterTag);
      check('tag chip marked pressed', qa('#tagChips .chip[aria-pressed="true"]').length === 1);
      q('#tagChips .chip[aria-pressed="true"]').click();

      var box = q('#onlyTasks');
      box.checked = true;
      box.dispatchEvent(new Event('change'));
      check('only-AI-tasks filter yields 415', q('#summary b').textContent === '415', q('#summary b').textContent);
      box.checked = false;
      box.dispatchEvent(new Event('change'));

      var presets = qa('#presets [data-min]').filter(function (b) { return b.getAttribute('data-min') === '0.3'; });
      presets[0].click();
      var shown = qa('#list .exp .n').map(function (n) { return parseFloat(n.textContent); });
      check('exposure preset keeps every row >= 30%', shown.length > 0 && Math.min.apply(null, shown) >= 29.9,
        'rows ' + shown.length + ', min ' + Math.min.apply(null, shown));

      q('#reset').click();
      check('reset restores all occupations', q('#summary b').textContent === '756', q('#summary b').textContent);

      q('[data-view="g2"]').click();
      check('2-digit group view has 22 rows', qa('#list .item[data-group]').length === 22,
        qa('#list .item[data-group]').length);
      q('#reset').click();

      check('no javascript errors', errors.length === 0, errors.join(' ; '));
    } catch (error) {
      check('harness crashed', false, String(error && error.stack || error));
    }
    flush();
  })();
})();
