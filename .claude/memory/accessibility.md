---
name: accessibility
description: "WCAG 2.2 AA is the standard; scripts/a11y_check.py gates every push (accessibility.yml), axe-core covers rendered pages; Calcite controls need their own label attribute; token contrast steps fixed Dec. 21, 2026"
metadata:
  type: project
---

TRPA builds web pages to WCAG 2.2 AA (covers the ADA Title II rule's WCAG 2.1 AA). The patterns live in the `trpa-accessibility` skill in trpa-agency/trpa-claude-skills. The audit and fix pass on Dec. 21, 2026 is written up in `docs/accessibility/audit-2026-12-21.md`.

- `scripts/a11y_check.py` and `scripts/contrast.py` are copies of the skill's scripts (a11y_check imports contrast from its own folder). `.github/workflows/accessibility.yml` runs `python scripts/a11y_check.py . --no-manual --fail-on fail` on pushes to main and mtb-edits and on PRs. Pages builds from main directly, so the check only gates a deploy if it is made a required status check on main. When the skill's scripts change, recopy both.
- The static scan cannot see JavaScript-rendered markup or computed colors. Run the skill's `axe_run.js` in the browser on any page you change (it found the gallery's faded `.host` text that the scan missed).
- Calcite controls (`calcite-switch`, `-select`, `-slider`, `-combobox`, `-segmented-control`, `-input`) take a `label` attribute matching the visible text. A native `<label>` around them does not reach into the shadow DOM.
- Never `outline: none` on `:focus` without a replacement. Border-color swaps on inputs keep the outline; the map view on qa/bmp/map.html hides the ring on mouse focus and draws one on `:focus-visible`.
- App shells: the app name in the header is the page's `<h1 class="hname">`, and `#appBody` carries `role="main"`.
- Contrast steps in `assets/trpa-tokens.css` (and the vendored qa/bmp copy): `--gray-text` `#626D7E`, agency `--status-warning-text` and `--brand-accent-text` `#AF570F`, EIP `--brand-primary` `#0079BE` (white labels pass; data colors keep `--eip-blue`), Tahoe Living `--brand-primary-text` `#526F61`. White text on orange uses `#AF570F` (gallery Beta pill, QA banner).
- Accepted: the `data-brand="ltinfo"` status colors and the Monitoring card header (white on `#789440`, 3.4 to 1) are sampled from the vendor's host and stay as sampled; they go to the vendor through the LT Info product manager. AG Grid's own DOM raises `aria-required-children` and `scrollable-region-focusable` in axe; that is the library, not our markup.

**Why:** Title II compliance date is April 26, 2027 unless counsel says otherwise; the token file is what every tool copies, so its failures spread.

**How to apply:** Run the scanner before committing page changes and axe on the rendered page; pick colors with `contrast.py --fix`. Related: [[design-system-tokens]], [[trpa-tools-site]].
