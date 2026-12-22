---
name: design-system-tokens
description: "The tools repo has a shared token stylesheet (assets/trpa-tokens.css) and a reference page (qa/data/design-system.html); new tools link the tokens, write CSS against --brand-*, and switch sub-brands with data-brand"
metadata:
  node_type: memory
  type: project
  originSessionId: 5bcc5440-ef8d-419f-bb0a-f08468122ed7
  modified: 2026-12-22T17:30:00.000Z
---

Since Oct. 9, 2026 the repo carries `assets/trpa-tokens.css` (raw palettes, semantic `--brand-*`, `--gray-*`, `--status-*`, `--chart-1..8`, plus the `--calcite-*` mapping) with three brand layers: default agency, `[data-brand="eip"]`, and `[data-brand="tahoe-living"]`. The design system page, now at `qa/data/design-system.html`, documents it with live specimens and a brand switcher; it is in apps.json (id `designsystem`, beta).

A fourth layer, `[data-brand="ltinfo"]`, previews Lake Tahoe Info embeds (platform tokens, not a TRPA brand). `data-site` picks the module: monitoring (default), thresholds, transportation, climate, eip, clarity, parcels, stormwater. Module colors (`--lti-mon-*`, `--lti-thr-*`, `--lti-trn-*`, `--lti-eip-*`, `--lti-clr-*`, `--lti-par-*`, `--lti-sw-*`, `--lti-cl-*`) were sampled from the live sites on Nov. 18, 2026; the shared nav bar is `#0b1f41`, not `--ltinfo-blue`. Climate chart colors come from the Python in trpa-agency/ClimateResilienceDashboard, not from its 2024 style guide document, which describes a palette no chart uses. The page documents this in section 18 (Modules, Climate Resilience Dashboard).

A fifth layer, `[data-brand="connecting-tahoe"]`, was added Dec. 22, 2026 for transportation plan and outreach sites. Only the palette of the Connecting Tahoe Style Guide is in use (six hex colors, no names, no font); the transportation team asked that its illustrations and graphics be left out for now. Names, text steps, and neutrals follow the TSMO Plan site (trpa-agency.github.io/TSMO, repo trpa-agency/TSMO), the first site built on the brand, which inlines its own `--ct-*` values: `--ct-teal` #044554, `--ct-blue` #2B94D1, `--ct-red` #BA5B53, `--ct-sage` #54746A, `--ct-green` #98CA4D, `--ct-gold` #E4CB3F, text steps `--ct-blue-text` #2273A3 and `--ct-red-text` #A7524B, body text #2B5561, page tint #F3F7F8, Open Sans with 800 headings, agency corners. One deliberate difference: `--ct-green-text` is #5B792E here, because TSMO's #5D7B2F is 4.4 to 1 on the green tint. Scope is a working choice: staff transportation tools stay agency, Transportation Tracker embeds stay LT Info. The logo (`assets/connecting-tahoe-logo.png`, transparent PNG) has dark lettering, so Connecting Tahoe headers are white with that logo first (62px) and the TRPA color logo after a hairline (46px). It carries two colors the guide omits, ring green #679650 and ring brown #9C6213, used as chart series 7 and 8, and its wordmark measures #0F4554, not the guide's #044554. Other logo formats are on the TRPA file share (F:, Transportation, Pictures and Graphics, Connecting Tahoe Logo), which Claude sessions cannot read. There is no Connecting Tahoe skill yet.

Monitoring Dashboard chart and map palettes (qualitative, sequential green, blue, orange, diverging blue to orange and teal to brown, each in 3, 5, 7, 10 classes, plus two 3 by 3 bivariate grids) live in `assets/ltinfo-monitoring-palettes.json`, with the 10 categories also as `--lti-mon-cat-1..10`; section 19 renders them from the JSON. Built in OKLab with linear lightness (Phosphor's method) and checked with the dataviz validator on `#f7f7f7`.

Contrast: on Dec. 21, 2026 four semantic tokens moved one step darker to pass WCAG AA text contrast (--gray-text, agency warning and accent text, EIP --brand-primary, Tahoe Living --brand-primary-text); see [[accessibility]]. Check any new token pair with scripts/contrast.py.

**Why:** Existing tools each inline their own `:root` tokens with small drifts (gray-text values, EIP blue text step, radius). The token file is the single place to fix that; the page documents what ships, not aspirations.

**How to apply:** New tools link the tokens file (or paste its `:root` block when they must be self-contained) and write CSS against `--brand-*` rather than `--trpa-*`. Put `data-brand` on `<body>` for EIP, Tahoe Living, or Connecting Tahoe tools; the shell stays agency. Keep the page in sync when a component convention changes. Related: [[plotly-before-arcgis-sdk]], [[trpa-tools-site]].
