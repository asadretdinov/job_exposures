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

  var DATA = JSON.parse(document.getElementById('dataset').textContent);

  (async function run() {
    try {
      var items = qa('#list .item[data-code]');
      check('initial list renders', items.length > 0, items.length + ' rows');
      check('summary shows a count', /[0-9]/.test(q('#summary').textContent), q('#summary').textContent.slice(0, 90));
      check('histogram has 15 bars', qa('#hist i').length === 15);
      check('zone chips', qa('#zoneChips [data-facet="zones"]').length === 4, qa('#zoneChips .chip').length);
      check('tag chips', qa('#tagChips .chip').length === 10);
      check('cluster chips', qa('#clusterChips .chip').length === 14);

      var subs = qa('.facet-sub');
      check('zone and tag facets are explained', subs.length === 2 &&
        subs.every(function (node) { return node.textContent.length > 60; }),
        subs.map(function (node) { return node.textContent.length; }).join('/'));
      check('how-to block lists its items', qa('#howtoList li').length === 7, qa('#howtoList li').length);
      var howtoText = q('#howtoList').textContent;
      check('how-to explains percentiles and penetration',
        howtoText.indexOf('p70') >= 0 && /0–100%/.test(howtoText), howtoText.slice(0, 60));
      check('zone chips carry tooltips', qa('#zoneChips .chip[title]').length === 4,
        (q('#zoneChips .chip') || {}).title && q('#zoneChips .chip').title.slice(0, 60));
      check('tag chips carry tooltips', qa('#tagChips .chip[title]').length === 10);
      var tagTip = q('#tagChips .chip').title || '';
      check('tag tooltip names its O*NET elements', tagTip.length > 80 && /%/.test(tagTip), tagTip.slice(0, 90));
      check('list row tags carry tooltips', qa('#list .item[data-code] .tag[title]').length > 0);
      check('histogram bars carry tooltips', qa('#hist i[title]').length === 15);

      items[0].click();
      check('drawer opens on row click', q('#drawer').classList.contains('open'));
      check('drawer title filled', q('#dTitle').textContent.length > 3, q('#dTitle').textContent);
      check('drawer has six KPIs', q('#dBody').querySelectorAll('.kpi').length === 6);
      check('drawer shows tasks or a note', !!q('#dBody table.tasks, #dBody .note-line'));
      check('every KPI explains itself', qa('#dBody .kpi[title]').length === 6,
        qa('#dBody .kpi[title]').length + ' of 6');
      check('profile bars explain themselves', qa('#dBody .meter[title]').length >= 6,
        qa('#dBody .meter[title]').length + ' titled meters');
      var meterTip = (q('#dBody .meter[title]') || {}).title || '';
      check('profile tooltip mentions the percentile', /p[0-9]/.test(meterTip), meterTip.slice(0, 80));
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
      check('escape closes the drawer', !q('#drawer').classList.contains('open'));

      var target = null, code = null;
      for (var k = 0; k < Math.min(items.length, 25) && !target; k++) {
        items[k].click();
        target = q('#dBody [data-toggle-tasks]');
        if (target) {
          code = items[k].getAttribute('data-code');
        } else {
          document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
        }
      }
      check('an occupation offers "show all tasks"', !!target, code || 'none in the first 25 rows');
      if (target) {
        var refs = DATA.tasks[code] || [];
        var exposed = refs.filter(function (r) { return r[1] > 0; }).length;
        var rest = q('#dBody tbody.rest');
        check('drawer lists the AI-exposed tasks first',
          qa('#dBody table.tasks tbody:first-child tr').length === exposed,
          exposed + ' exposed rows');
        check('unaffected tasks are hidden by default',
          !!rest && rest.hidden === true && refs.length - exposed === rest.querySelectorAll('tr').length,
          rest ? rest.querySelectorAll('tr').length + ' hidden of ' + refs.length : 'no rest body');
        check('unaffected rows are greyed and labelled',
          rest && qa('#dBody tbody.rest tr.off .pill').length === rest.querySelectorAll('tr').length);
        target.click();
        check('show-all expands the whole O*NET task list',
          rest.hidden === false && qa('#dBody table.tasks tr').length === refs.length,
          qa('#dBody table.tasks tr').length + ' of ' + refs.length);
        check('button turns into a collapse control', target.getAttribute('aria-expanded') === 'true',
          target.textContent);
        var shownRow = q('#dBody tbody.rest tr td');
        check('expanded task text is real', !!shownRow && shownRow.textContent.trim().length > 10,
          shownRow && shownRow.textContent.slice(0, 70));
        target.click();
        check('collapse hides them again', rest.hidden === true && target.getAttribute('aria-expanded') === 'false');

        q('#langRu').click();
        q('#list .item[data-code="' + code + '"]').click();
        var ruBtn = q('#dBody [data-toggle-tasks]');
        check('language switch keeps the drawer open', q('#drawer').classList.contains('open'));
        if (ruBtn) ruBtn.click();
        var ruRow = q('#dBody tbody.rest tr td');
        check('expanded tasks read in Russian',
          !!ruRow && /[А-Яа-я]/.test(ruRow.textContent) && /[А-Яа-я]/.test(q('#howtoList').textContent),
          ruRow && ruRow.textContent.slice(0, 70));
        check('russian how-to mentions проникновение', q('#howtoList').textContent.indexOf('Проникновение') >= 0);
        q('#langEn').click();
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
      }

      check('no horizontal overflow at the current width',
        document.documentElement.scrollWidth <= window.innerWidth + 1,
        document.documentElement.scrollWidth + ' > ' + window.innerWidth);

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
