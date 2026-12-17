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

  function cardHTML(app, catColor) {
    const thumb = app.thumbnail
      ? `<div class="thumb" style="--cat-color:${catColor}; background-image:url('${base}${app.thumbnail}')"></div>`
      : `<div class="thumb placeholder" style="--cat-color:${catColor}">${app.title.charAt(0)}</div>`;
    const tags = (app.tags || []).map(t => `<span class="tag">${t}</span>`).join('');
    const isAbsolute = /^[a-z]+:\/\//i.test(app.url);
    const host = isAbsolute ? hostOf(app.url) : location.hostname.replace(/^www\./, '');
    return `<a class="app-card" href="${resolveUrl(app.url)}" target="_blank" rel="noopener" data-search="${(app.title + ' ' + app.description + ' ' + (app.tags || []).join(' ')).toLowerCase()}">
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
      ? `<a href="${catRoot}${cat.slug}/">${cat.name}</a><span class="view-all">View section &rsaquo;</span>`
      : cat.name;
    const cards = apps.map(a => cardHTML(a, cat.color)).join('');
    const body = apps.length
      ? `<div class="card-grid">${cards}</div>`
      : `<p class="empty-note">${cfg.qa ? 'Nothing in development in this category.' : 'Apps coming soon.'}</p>`;
    return `<section class="category-section" style="--cat-color:${cat.color}" data-category="${cat.slug}">
      <h2>${heading}</h2>
      <p class="cat-desc">${cat.description}</p>
      ${body}
    </section>`;
  }

  function wireSearch() {
    const input = document.getElementById('app-search');
    if (!input) return;
    input.addEventListener('calciteInputInput', function () {
      const q = (input.value || '').trim().toLowerCase();
      document.querySelectorAll('.app-card').forEach(card => {
        card.style.display = !q || card.dataset.search.includes(q) ? '' : 'none';
      });
      document.querySelectorAll('.category-section').forEach(sec => {
        const anyVisible = [...sec.querySelectorAll('.app-card')].some(c => c.style.display !== 'none');
        sec.style.display = anyVisible || !q ? '' : 'none';
      });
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

      wireSearch();
    })
    .catch(err => {
      const target = document.getElementById('gallery');
      if (target) target.innerHTML = '<p class="empty-note">Unable to load the app list. Please try again later.</p>';
      console.error('Failed to load apps.json', err);
    });
})();
