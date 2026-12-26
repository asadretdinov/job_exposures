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
      var points = qa('#scatter circle[data-code]');
      check('scatter plots one point per occupation', points.length === 756, points.length + ' points');
      check('scatter has four quadrant buttons', qa('#quadBtns [data-quad]').length === 4);
      check('scatter legend lists 14 clusters',
        qa('#scatterLegend .legend-item:not(.legend-size)').length === 14,
        qa('#scatterLegend .legend-item:not(.legend-size)').length + ' colour items');
      check('scatter legend keys the dot size', qa('#scatterLegend .legend-size').length === 3,
        qa('#scatterLegend .legend-size').length + ' size items');
      var radii = points.map(function (node) { return Number(node.getAttribute('r')); });
      var rMin = Math.min.apply(null, radii), rMax = Math.max.apply(null, radii);
      var distinct = {};
      radii.forEach(function (r) { distinct[r.toFixed(2)] = 1; });
      check('dot size encodes highest task β over mean β',
        rMin >= 3.19 && rMax <= 8.01 && rMax > rMin * 1.5 && Object.keys(distinct).length > 50,
        'r ' + rMin + '–' + rMax + ', ' + Object.keys(distinct).length + ' distinct radii');
      check('a spiky occupation gets the biggest dot',
        Number(q('#scatter circle[data-code="49-9063"]').getAttribute('r')) === rMax,
        q('#scatter circle[data-code="49-9063"]').getAttribute('r'));
      check('a flat-β occupation gets the smallest dot',
        Number(q('#scatter circle[data-code="15-2021"]').getAttribute('r')) === rMin,
        q('#scatter circle[data-code="15-2021"]').getAttribute('r'));
      check('big dots are painted first', radii.indexOf(rMax) < radii.indexOf(rMin),
        'first r ' + radii[0] + ', last r ' + radii[radii.length - 1]);
      check('every dot carries its ratio', qa('#scatter circle[data-code][data-ratio]').length === points.length);
      var tip = q('#dotTip');
      var spiky = q('#scatter circle[data-code="49-9063"]');
      check('hover card starts hidden', tip.hidden === true);
      spiky.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
      check('hovering a dot opens its card', tip.hidden === false && tip.offsetHeight > 40,
        Math.round(tip.offsetWidth) + 'x' + Math.round(tip.offsetHeight));
      check('card is built as one row per number', tip.querySelectorAll('.dt-row').length === 3 &&
        !!tip.querySelector('.dt-name') && !!tip.querySelector('.dt-cluster'),
        tip.querySelectorAll('.dt-row').length + ' rows: ' +
        Array.prototype.map.call(tip.querySelectorAll('.dt-row'), function (r) {
          return r.textContent.trim().replace(/\s+/g, ' ');
        }).join(' | '));
      check('card spells out the ratio', /37\.0×/.test(tip.textContent), tip.textContent.slice(0, 120));
      var tipBox = tip.getBoundingClientRect(), secBox = q('#scatterBox').getBoundingClientRect();
      check('card stays inside the chart block',
        tipBox.left >= secBox.left - 1 && tipBox.right <= secBox.right + 1,
        Math.round(tipBox.left - secBox.left) + ' / ' + Math.round(secBox.right - tipBox.right));
      spiky.dispatchEvent(new MouseEvent('mouseout', { bubbles: true }));
      check('card closes when the pointer leaves the dot', tip.hidden === true);
      var flat = qa('#scatter circle[data-code]').filter(function (c) {
        return c.getAttribute('data-ratio') === '1.0';
      })[0];
      flat.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
      check('card reads 1× for an evenly rated occupation',
        /1\.0×/.test(tip.textContent), tip.textContent.slice(0, 120));
      flat.dispatchEvent(new MouseEvent('mouseout', { bubbles: true }));
      var noBeta = qa('#scatter circle[data-code]').filter(function (c) {
        return c.getAttribute('data-ratio') === '0';
      })[0];
      noBeta.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
      check('card explains a dot with no rated task',
        /above 0/.test(tip.textContent) && !/×/.test(tip.textContent), tip.textContent.slice(0, 120));
      noBeta.dispatchEvent(new MouseEvent('mouseout', { bubbles: true }));
      check('scatter explains itself', (q('#scatter').getAttribute('aria-label') || '').length > 40,
        (q('#scatter').getAttribute('aria-label') || '').slice(0, 60));
      var svgBox = q('#scatter').getBoundingClientRect();
      var viewBox = (q('#scatter').getAttribute('viewBox') || '').split(' ');
      check('scatter declares a viewBox and draws at full size',
        viewBox.length === 4 && viewBox[0] === '0' && viewBox[1] === '0' &&
        Number(viewBox[2]) > 500 && Number(viewBox[3]) > 300 &&
        svgBox.width >= 700 && svgBox.height >= 350,
        Math.round(svgBox.width) + 'x' + Math.round(svgBox.height) + ' viewBox ' + viewBox.join(' '));
      var sectionBox = q('#scatterBox').getBoundingClientRect();
      var mainBox = q('main').getBoundingClientRect();
      check('scatter block is centred in the page',
        Math.abs((sectionBox.left - mainBox.left) - (mainBox.right - sectionBox.right)) < 3,
        'left gap ' + Math.round(sectionBox.left - mainBox.left) +
        ', right gap ' + Math.round(mainBox.right - sectionBox.right));
      check('scatter fills its section width',
        Math.abs(svgBox.width - sectionBox.width) < 2,
        Math.round(svgBox.width) + ' of ' + Math.round(sectionBox.width));
      var tickLabels = qa('#scatter .tlabel').map(function (node) { return node.textContent; });
      check('exposure axis runs 0-100%',
        tickLabels.indexOf('0%') >= 0 && tickLabels.indexOf('100%') >= 0, tickLabels.join(' '));
      var plotBox = q('#scatter .plot');
      check('plot box matches the declared geometry',
        parseFloat(plotBox.getAttribute('x')) > 40 && parseFloat(plotBox.getAttribute('width')) > 700 &&
        parseFloat(plotBox.getAttribute('height')) > 400,
        plotBox.getAttribute('width') + ' x ' + plotBox.getAttribute('height'));
      var plotL = parseFloat(plotBox.getAttribute('x')), plotT = parseFloat(plotBox.getAttribute('y'));
      var plotR = plotL + parseFloat(plotBox.getAttribute('width'));
      var plotB = plotT + parseFloat(plotBox.getAttribute('height'));
      var spilling = points.filter(function (node) {
        var cx = parseFloat(node.getAttribute('cx')), cy = parseFloat(node.getAttribute('cy'));
        var r = parseFloat(node.getAttribute('r'));
        return cx - r < plotL - 0.5 || cx + r > plotR + 0.5 ||
               cy - r < plotT - 0.5 || cy + r > plotB + 0.5;
      });
      check('no dot spills out of the plot', spilling.length === 0,
        spilling.length + ' dots outside ' + plotL + ',' + plotT + ' → ' + plotR + ',' + plotB);
      check('list rows show exposure and beta', items.length > 0 &&
        items.every(function (node) { return node.querySelectorAll('.exp .line').length === 2; }));
      check('zone chips', qa('#zoneChips [data-facet="zones"]').length === 4, qa('#zoneChips .chip').length);
      check('tag chips', qa('#tagChips .chip').length === 10);
      check('cluster chips', qa('#clusterChips .chip').length === 14);

      var subs = qa('.facet-sub');
      check('zone and tag facets are explained', subs.length === 2 &&
        subs.every(function (node) { return node.textContent.length > 60; }),
        subs.map(function (node) { return node.textContent.length; }).join('/'));
      var zoneBox = q('#zoneBox'), tagBox = q('#tagBox');
      check('zone and tag facets collapse behind a plus',
        !!zoneBox && !!tagBox && zoneBox.tagName === 'DETAILS' && tagBox.tagName === 'DETAILS' &&
        !zoneBox.open && !tagBox.open &&
        !!zoneBox.querySelector('summary.h') && !!tagBox.querySelector('summary.h') &&
        !!tagBox.querySelector('summary.h #tagMode'),
        zoneBox && (zoneBox.tagName + ' open=' + zoneBox.open + ', ' + tagBox.tagName + ' open=' + tagBox.open));
      zoneBox.open = true;
      tagBox.open = true;
      var modeText = q('#tagMode').textContent;
      q('#tagMode').click();
      check('tag mode switch keeps the facet open', tagBox.open === true && q('#tagMode').textContent !== modeText,
        modeText + ' -> ' + q('#tagMode').textContent);
      check('tag mode switch leaves the list alone', q('#summary b').textContent === '756',
        q('#summary b').textContent);
      q('#tagMode').click();
      check('tag mode switch goes both ways', q('#tagMode').textContent === modeText,
        q('#tagMode').textContent);
      check('how-to block lists its items', qa('#howtoList li').length === 9, qa('#howtoList li').length);
      var howtoText = q('#howtoList').textContent;
      check('how-to explains percentiles and penetration',
        howtoText.indexOf('p70') >= 0 && /0–100%/.test(howtoText), howtoText.slice(0, 60));
      check('how-to explains the β ratio scale',
        /1×/.test(howtoText) && /10×/.test(howtoText) && /logarithmic/i.test(howtoText) &&
        /mean β/.test(howtoText), howtoText.slice(-90));
      check('zone chips carry tooltips', qa('#zoneChips .chip[title]').length === 4,
        (q('#zoneChips .chip') || {}).title && q('#zoneChips .chip').title.slice(0, 60));
      check('tag chips carry tooltips', qa('#tagChips .chip[title]').length === 10);
      var tagTip = q('#tagChips .chip').title || '';
      check('tag tooltip names its O*NET elements', tagTip.length > 80 && /%/.test(tagTip), tagTip.slice(0, 90));
      check('list row tags carry tooltips', qa('#list .item[data-code] .tag[title]').length > 0);

      // Flipping the tag mode re-rendered the list, so re-read the rows.
      items = qa('#list .item[data-code]');
      items[0].click();
      check('drawer opens on row click', q('#drawer').classList.contains('open'));
      check('drawer title filled', q('#dTitle').textContent.length > 3, q('#dTitle').textContent);
      check('drawer has seven KPIs', q('#dBody').querySelectorAll('.kpi').length === 7,
        q('#dBody').querySelectorAll('.kpi').length + ' KPIs');
      check('drawer shows tasks or a note', !!q('#dBody table.tasks, #dBody .note-line'));
      check('every KPI explains itself', qa('#dBody .kpi[title]').length === 7,
        qa('#dBody .kpi[title]').length + ' of 7');
      check('second KPI is the theoretical potential', /β/.test(qa('#dBody .kpi')[1].textContent),
        qa('#dBody .kpi')[1].textContent.slice(0, 60));
      var betaNote = (q('#dBody .note-line') || {}).textContent || '';
      check('drawer names the top task and its ratio', /× the mean/.test(betaNote), betaNote.slice(-70));
      check('task rows carry a beta cell', qa('#dBody table.tasks td.bcol').length > 0,
        qa('#dBody table.tasks td.bcol').length + ' beta cells');

      // The task list follows the numbers; the description folds under a "+" below it.
      var drawerBlocks = Array.prototype.slice.call(q('#dBody').children);
      var aboutBox = q('#aboutBox');
      var kpiSlot = drawerBlocks.findIndex(function (n) { return !!n.querySelector('.kpis'); });
      var taskSlot = drawerBlocks.findIndex(function (n) { return !!n.querySelector('table.tasks'); });
      var aboutSlot = drawerBlocks.findIndex(function (n) { return n.id === 'aboutBox'; });
      check('task list follows the summary numbers', kpiSlot === 0 && taskSlot === 1,
        'kpi block ' + kpiSlot + ', task block ' + taskSlot + ' of ' + drawerBlocks.length);
      check('occupation description is collapsed below the tasks',
        !!aboutBox && aboutBox.tagName === 'DETAILS' && aboutSlot > taskSlot &&
          aboutSlot === drawerBlocks.length - 1 && !aboutBox.open &&
          !!aboutBox.querySelector('summary.h'),
        aboutBox ? aboutBox.tagName + ' open=' + aboutBox.open + ' slot ' + aboutSlot : 'no #aboutBox');
      aboutBox.open = true;
      check('opening the description reveals clusters and profile',
        !!aboutBox.querySelector('.chip') && qa('#aboutBox .meter[title]').length >= 6,
        qa('#aboutBox .meter[title]').length + ' meters');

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
          qa('#dBody table.tasks tbody:not(.rest) tr').length === exposed,
          exposed + ' exposed rows');
        check('task table headers name the beta column',
          qa('#dBody table.tasks thead th').length === 3 &&
          /β/.test(q('#dBody table.tasks thead th.bcol').textContent),
          q('#dBody table.tasks thead th.bcol').textContent);
        check('unaffected tasks are hidden by default',
          !!rest && rest.hidden === true && refs.length - exposed === rest.querySelectorAll('tr').length,
          rest ? rest.querySelectorAll('tr').length + ' hidden of ' + refs.length : 'no rest body');
        check('unaffected rows are greyed and labelled',
          rest && qa('#dBody tbody.rest tr.off .pill').length === rest.querySelectorAll('tr').length);
        target.click();
        check('show-all expands the whole O*NET task list',
          rest.hidden === false && qa('#dBody table.tasks tbody tr').length === refs.length,
          qa('#dBody table.tasks tbody tr').length + ' of ' + refs.length);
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
      check('group rows show exposure and beta', groups.length > 0 && groups.every(function (g) {
        return g.querySelectorAll('.exp .line').length === 2;
      }));
      check('scatter stays occupation-level in group view',
        qa('#scatter circle[data-code]').length === 756, qa('#scatter circle[data-code]').length);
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
      var shown = qa('#list .exp .n:not(.dim)').map(function (n) { return parseFloat(n.textContent); });
      check('exposure preset keeps every row >= 30%', shown.length > 0 && Math.min.apply(null, shown) >= 29.9,
        'rows ' + shown.length + ', min ' + Math.min.apply(null, shown));

      q('#reset').click();
      check('reset restores all occupations', q('#summary b').textContent === '756', q('#summary b').textContent);

      var point = q('#scatter circle[data-code]');
      var pointCode = point.getAttribute('data-code');
      point.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      check('scatter point opens the drawer',
        q('#drawer').classList.contains('open') && q('#dTitle').textContent.length > 3,
        pointCode + ' · ' + q('#dTitle').textContent.slice(0, 40));
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
      check('escape still closes the drawer first', !q('#drawer').classList.contains('open'));

      q('#quadBtns [data-quad="qBothHigh"]').click();
      var narrowed = parseInt(q('#summary b').textContent, 10) || 0;
      check('quadrant button filters the list', narrowed > 0 && narrowed < 756, '756 -> ' + narrowed);
      check('quadrant button marked pressed', qa('#quadBtns [aria-pressed="true"]').length === 1);
      check('quadrant filter plots only its points',
        qa('#scatter circle[data-code]').length === narrowed, qa('#scatter circle[data-code]').length);
      check('beta selection shows a chip', !!q('#summary [data-clear-beta]'));
      check('scatter reset button shows up', !q('#scatterReset').hidden);
      q('#quadBtns [data-quad="qBothHigh"]').click();
      check('second quadrant click clears the filter', q('#summary b').textContent === '756',
        q('#summary b').textContent);
      check('scatter reset button hides again', q('#scatterReset').hidden);

      q('#quadBtns [data-quad="qPotentialAhead"]').click();
      check('potential-ahead quadrant narrows the list too',
        (parseInt(q('#summary b').textContent, 10) || 0) > 0 &&
        (parseInt(q('#summary b').textContent, 10) || 0) < 756, q('#summary b').textContent);
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
      check('escape clears the beta selection', q('#summary b').textContent === '756' &&
        !q('#summary [data-clear-beta]'), q('#summary b').textContent);

      var bslider = q('#bmin');
      bslider.value = '0.5';
      bslider.dispatchEvent(new Event('input'));
      var betas = qa('#list .exp .n.dim').map(function (n) {
        return parseFloat(n.textContent.replace('β', ''));
      });
      check('beta slider keeps every row at beta >= 0.5',
        betas.length > 0 && Math.min.apply(null, betas) >= 0.499,
        'rows ' + betas.length + ', min ' + Math.min.apply(null, betas));
      check('beta slider label updates', q('#brange').textContent.indexOf('0.50') >= 0, q('#brange').textContent);
      q('#reset').click();
      check('reset clears the beta slider', q('#bmin').value === '0' && !q('#summary [data-clear-beta]'));

      // drag a rectangle on the plot: its edges become the beta and exposure bounds
      var svgNode = q('#scatter');
      var plot = q('#scatter .plot');
      var px = parseFloat(plot.getAttribute('x')), py = parseFloat(plot.getAttribute('y'));
      var pw = parseFloat(plot.getAttribute('width')), ph = parseFloat(plot.getAttribute('height'));
      var ctm = svgNode.getScreenCTM();
      function screenAt(x, y) {
        var pt = svgNode.createSVGPoint();
        pt.x = x;
        pt.y = y;
        var moved = pt.matrixTransform(ctm);
        return { x: moved.x, y: moved.y };
      }
      // The vertical axis spans 0-100%, so 0.25/0.75 of the plot height are
      // exposures of 75% and 25%.
      var dragA = screenAt(px + pw * 0.5, py + ph * 0.25);
      var dragB = screenAt(px + pw * 0.9, py + ph * 0.75);
      svgNode.dispatchEvent(new MouseEvent('mousedown',
        { bubbles: true, clientX: dragA.x, clientY: dragA.y, button: 0 }));
      document.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX: dragB.x, clientY: dragB.y }));
      check('drag shows a selection rectangle', !!q('#scatter .brush'));
      document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, clientX: dragB.x, clientY: dragB.y }));
      var brushed = parseInt(q('#summary b').textContent, 10) || 0;
      var expectedBrush = Object.keys(DATA.occs).filter(function (c) {
        var o = DATA.occs[c];
        return o.tb >= 0.5 - 1e-9 && o.tb <= 0.9 + 1e-9 &&
               o.e >= 0.25 - 1e-9 && o.e <= 0.75 + 1e-9;
      }).length;
      check('drag rectangle filters both axes', expectedBrush > 0 && brushed === expectedBrush,
        'list ' + brushed + ', expected ' + expectedBrush);
      check('brush selection marks the beta range', /0\.50/.test((q('#summary [data-clear-beta]') || {}).textContent || ''),
        (q('#summary [data-clear-beta]') || {}).textContent);
      q('#scatterReset').click();
      check('scatter reset restores all occupations', q('#summary b').textContent === '756',
        q('#summary b').textContent);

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
