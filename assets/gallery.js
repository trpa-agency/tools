/* TRPA Tools, gallery renderer.
   Each page sets window.GALLERY_CONFIG = { base: '' | '..' | '../..', category: null | 'slug', qa: bool }
   before loading this script. base always points at the repo root, where apps.json lives.
   Production pages (qa false) list apps without "beta": true; QA pages under qa/ list only beta apps. */
(function () {
  const cfg = Object.assign({ base: '', category: null, qa: false }, window.GALLERY_CONFIG || {});
  const base = cfg.base ? cfg.base.replace(/\/$/, '') + '/' : '';
  // Category landing pages: root folders for production, qa/ folders for QA
  const catRoot = base + (cfg.qa ? 'qa/' : '');
  const inView = a => !!a.beta === !!cfg.qa;

  function hostOf(url) {
    try { return new URL(url).hostname.replace(/^www\./, ''); }
    catch (e) { return ''; }
  }

  function resolveUrl(url) {
    // Absolute URLs pass through; repo-relative URLs get the page's base prefix
    return /^[a-z]+:\/\//i.test(url) ? url : base + url;
  }

  function escAttr(s) {
    return String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
  }

  function cardHTML(app, cat) {
    const catColor = cat.color;
    // Search text: the card's own words, and separately its section's name and
    // description, which search falls back to when no card matches on its own words
    const search = [app.title, app.description, (app.tags || []).join(' ')].join(' ').toLowerCase();
    const section = (cat.name + ' ' + cat.description).toLowerCase();
    const thumb = app.thumbnail
      ? `<div class="thumb" style="--cat-color:${catColor}; background-image:url('${base}${app.thumbnail}')"></div>`
      : `<div class="thumb placeholder" style="--cat-color:${catColor}">${app.title.charAt(0)}</div>`;
    const tags = (app.tags || []).map(t => `<span class="tag">${t}</span>`).join('');
    const isAbsolute = /^[a-z]+:\/\//i.test(app.url);
    const host = isAbsolute ? hostOf(app.url) : location.hostname.replace(/^www\./, '');
    return `<a class="app-card" href="${resolveUrl(app.url)}" target="_blank" rel="noopener" data-search="${escAttr(search)}" data-section="${escAttr(section)}">
      ${thumb}
      <div class="card-body">
        <h3>${app.title}${app.beta ? ' <span class="beta-pill">Beta</span>' : ''}</h3>
        <p>${app.description}</p>
      </div>
      <div class="card-footer">
        <span>${tags}</span>
        <span class="host">${host}</span>
      </div>
    </a>`;
  }

  function sectionHTML(cat, apps, linkHeading) {
    const heading = linkHeading
      ? `<a href="${catRoot}${cat.slug}/">${cat.name} <span class="view-all">View section <span aria-hidden="true">&rsaquo;</span></span></a>`
      : cat.name;
    const cards = apps.map(a => cardHTML(a, cat)).join('');
    const body = apps.length
      ? `<div class="card-grid">${cards}</div>`
      : `<p class="empty-note">${cfg.qa ? 'Nothing in development in this category.' : 'Apps coming soon.'}</p>`;
    return `<section class="category-section" style="--cat-color:${cat.color}" data-category="${cat.slug}">
      <h2>${heading}</h2>
      <p class="cat-desc">${cat.description}</p>
      ${body}
    </section>`;
  }

  // Query words: split on anything that is not a letter or digit, and drop a plural
  // ending so "maps" finds "map" and "properties" finds "property". Words are matched
  // as substrings, so the shorter stem can only widen a match.
  function queryWords(q) {
    return q.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean).map(w =>
      w.length > 4 && w.endsWith('ies') ? w.slice(0, -3)
        : w.length > 3 && w.endsWith('s') && !w.endsWith('ss') ? w.slice(0, -1)
        : w);
  }

  function wireSearch(cats) {
    const input = document.getElementById('app-search');
    const target = document.getElementById('gallery');
    if (!input || !target) return;

    const cards = [...target.querySelectorAll('.app-card')];
    const sections = [...target.querySelectorAll('.category-section')];

    // A section page searches one section only, so its no-match message says so
    const hint = cfg.category && cats[0]
      ? `This search covers ${cats[0].name} only. Try different words, or <a href="${catRoot}">search all maps, apps, and tools</a>.`
      : 'Try fewer or different words, or clear the search to see every tool.';
    target.insertAdjacentHTML('beforeend',
      `<div class="search-empty" id="search-empty" hidden>
        <p><strong id="search-empty-title"></strong>${hint}</p>
        <calcite-button id="search-clear" appearance="outline" icon-start="x" scale="m">Clear search</calcite-button>
      </div>
      <p class="sr-only" id="search-status" role="status"></p>`);
    const empty = document.getElementById('search-empty');
    const title = document.getElementById('search-empty-title');
    const status = document.getElementById('search-status');
    let statusTimer;

    function apply() {
      // Every word typed must appear in a card's own text, in any order. If no card
      // matches that way, the section's name and description count too, so "planning"
      // or "property" shows the section whose description uses the word.
      const words = queryWords(input.value || '');
      const own = c => words.every(w => c.dataset.search.includes(w));
      const wide = c => words.every(w => c.dataset.search.includes(w) || c.dataset.section.includes(w));
      let hits = cards.filter(own);
      if (!hits.length) hits = cards.filter(wide);
      const shown = hits.length;
      cards.forEach(card => { card.style.display = hits.includes(card) ? '' : 'none'; });
      sections.forEach(sec => {
        const anyVisible = [...sec.querySelectorAll('.app-card')].some(c => c.style.display !== 'none');
        sec.style.display = anyVisible || !words.length ? '' : 'none';
      });

      const none = words.length > 0 && shown === 0;
      if (none) title.textContent = `No tools match "${(input.value || '').trim()}".`;
      empty.hidden = !none;

      // Screen readers hear the outcome once typing pauses, not on every key
      clearTimeout(statusTimer);
      statusTimer = setTimeout(() => {
        status.textContent = !words.length ? ''
          : none ? title.textContent
          : `${shown} of ${cards.length} ${cards.length === 1 ? 'tool' : 'tools'} shown.`;
      }, 400);
    }

    input.addEventListener('calciteInputInput', apply);
    document.getElementById('search-clear').addEventListener('click', () => {
      input.value = '';
      apply();
      input.setFocus();
    });
  }

  // no-cache revalidates with the server on every load (a 304 when unchanged), so
  // registry edits show at once instead of after GitHub Pages' 10-minute max-age
  fetch(base + 'apps.json', { cache: 'no-cache' })
    .then(r => r.json())
    .then(data => {
      const target = document.getElementById('gallery');
      if (!target) return;

      const apps = data.apps.filter(inView);
      const has = slug => apps.some(a => a.category === slug);
      // The QA home skips categories with nothing in development
      const cats = cfg.category
        ? data.categories.filter(c => c.slug === cfg.category)
        : data.categories.filter(c => !cfg.qa || has(c.slug));

      target.innerHTML = cats.map(cat =>
        sectionHTML(cat, apps.filter(a => a.category === cat.slug), !cfg.category)
      ).join('');

      // Category nav pills on the home page
      const pills = document.getElementById('cat-pills');
      if (pills && !cfg.category) {
        pills.innerHTML = cats.map(c =>
          `<a class="cat-pill" style="--pill-color:${c.color}" href="${catRoot}${c.slug}/">${c.name}</a>`
        ).join('');
      }

      wireSearch(cats);
    })
    .catch(err => {
      const target = document.getElementById('gallery');
      if (target) target.innerHTML = '<p class="empty-note">Unable to load the app list. Please try again later.</p>';
      console.error('Failed to load apps.json', err);
    });
})();
