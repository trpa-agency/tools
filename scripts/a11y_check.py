"""Static WCAG 2.2 AA scan of HTML files. Standard library only.

Finds the failures that can be proven from source: missing language, title,
alt text, form labels, button and link names, iframe titles, heading order,
zoom blocking, positive tabindex, removed focus outlines, and text contrast
where a CSS rule sets both a color and a background. It also lists the
manual checks each page needs (charts, maps, video, keyboard, reflow).

This is the first pass, not the audit. Source scanning cannot see what
JavaScript renders, so run axe-core in a browser on the live page as well
(see SKILL.md, step 3).

Usage:
    python a11y_check.py PATH [PATH ...]      files or folders, recursive
    python a11y_check.py site/ --json          machine readable
    python a11y_check.py site/ --fail-on warn  nonzero exit on warnings too

Exit code is 1 when any failure is found (or warning, with --fail-on warn),
so it can gate a GitHub Actions run.
"""
import argparse
import json
import os
import re
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from contrast import ratio, parse_hex  # noqa: E402

SKIP_DIRS = {".git", "node_modules", "_site", "vendor", ".jekyll-cache", "dist", "evals"}
FORM_TAGS = {"input", "select", "textarea"}
NO_LABEL_INPUTS = {"hidden", "submit", "reset", "button", "image"}
VAGUE_LINKS = {"click here", "here", "read more", "more", "learn more", "link", "this",
               "this link", "details", "go"}
CALCITE_NEEDS_LABEL = {"calcite-combobox", "calcite-switch", "calcite-slider",
                       "calcite-loader", "calcite-select", "calcite-input-date-picker",
                       "calcite-segmented-control", "calcite-rating"}


class Finding:
    def __init__(self, level, sc, line, msg):
        self.level, self.sc, self.line, self.msg = level, sc, line, msg

    def as_dict(self):
        return {"level": self.level, "sc": self.sc, "line": self.line, "message": self.msg}


class Scanner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.findings = []
        self.html_lang = None
        self.saw_html = False
        self.title_text = None
        self.in_title = False
        self.headings = []          # (level, line)
        self.ids = {}               # id -> [lines]
        self.label_for = set()
        self.labelledby_refs = []   # (ref, line)
        self.controls = []          # (tag, attrs, line, wrapped_in_label)
        self.label_depth = 0
        self.calcite_label_depth = 0
        self.open_named = []        # stack of dicts for <a>, <button>, custom buttons
        self.styles = []            # inline <style> text
        self.in_style = False
        self.stylesheets = []       # href values
        self.inline_style_attrs = []  # (style, line)
        self.has_main = False
        self.has_map = False
        self.scripts = []
        self.in_script = False
        self.media = []             # (tag, attrs, line, has_track)
        self.open_media = None

    def add(self, level, sc, msg, line=None):
        self.findings.append(Finding(level, sc, line or self.getpos()[0], msg))

    # ---- tag handling --------------------------------------------------
    def handle_starttag(self, tag, attrs_list):
        a = {k: (v if v is not None else "") for k, v in attrs_list}
        line = self.getpos()[0]
        if "id" in a and a["id"]:
            self.ids.setdefault(a["id"], []).append(line)
        for ref_attr in ("aria-labelledby", "aria-describedby", "aria-controls"):
            for ref in a.get(ref_attr, "").split():
                self.labelledby_refs.append((ref, line, ref_attr))
        if a.get("role") == "main":
            self.has_main = True
        if "tabindex" in a:
            try:
                if int(a["tabindex"]) > 0:
                    self.add("warn", "2.4.3", f'tabindex="{a["tabindex"]}" overrides the natural focus order; use 0 or -1', line)
            except ValueError:
                pass
        if "style" in a:
            self.inline_style_attrs.append((a["style"], line))
        # text counts toward the name of any open link or button
        if tag == "img" and self.open_named and a.get("alt", "").strip():
            self.open_named[-1]["text"] += " " + a["alt"]
        if tag == "svg" and self.open_named and (a.get("aria-label") or a.get("title")):
            self.open_named[-1]["text"] += " " + (a.get("aria-label") or a.get("title"))

        if tag == "html":
            self.saw_html = True
            self.html_lang = a.get("lang", "").strip()
        elif tag == "title":
            self.in_title = True
            self.title_text = self.title_text or ""
        elif tag == "style":
            self.in_style = True
            self.styles.append("")
        elif tag == "script":
            self.in_script = True
            self.scripts.append("")
        elif tag == "link" and "stylesheet" in a.get("rel", "").lower():
            self.stylesheets.append(a.get("href", ""))
        elif tag == "meta" and a.get("name", "").lower() == "viewport":
            c = a.get("content", "").replace(" ", "").lower()
            if "user-scalable=no" in c or "user-scalable=0" in c:
                self.add("fail", "1.4.4", "viewport blocks zoom (user-scalable=no)", line)
            m = re.search(r"maximum-scale=([\d.]+)", c)
            if m and float(m.group(1)) < 2:
                self.add("fail", "1.4.4", f"viewport caps zoom at maximum-scale={m.group(1)}; remove it", line)
        elif tag == "main":
            self.has_main = True
        elif re.fullmatch(r"h[1-6]", tag):
            self.headings.append((int(tag[1]), line))
        elif tag == "img":
            if "alt" not in a and a.get("role") not in ("presentation", "none") and a.get("aria-hidden") != "true":
                self.add("fail", "1.1.1", f'<img src="{a.get("src", "")[:60]}"> has no alt attribute; use alt="" if decorative', line)
        elif tag == "area" and "alt" not in a:
            self.add("fail", "1.1.1", "<area> has no alt", line)
        elif tag == "iframe":
            if not (a.get("title", "").strip() or a.get("aria-label", "").strip()):
                self.add("fail", "4.1.2", f'<iframe src="{a.get("src", "")[:60]}"> has no title', line)
        elif tag == "label":
            self.label_depth += 1
            if a.get("for"):
                self.label_for.add(a["for"])
        elif tag in FORM_TAGS:
            itype = a.get("type", "text").lower()
            if tag == "input" and itype in NO_LABEL_INPUTS:
                if itype == "image" and not a.get("alt"):
                    self.add("fail", "1.1.1", '<input type="image"> has no alt', line)
            else:
                self.controls.append((tag, a, line, self.label_depth > 0))
        elif tag in ("video", "audio"):
            self.open_media = {"tag": tag, "attrs": a, "line": line, "track": False}
            if "autoplay" in a and "muted" not in a:
                self.add("fail", "1.4.2", f"<{tag}> autoplays with sound", line)
            elif "autoplay" in a:
                self.add("warn", "2.2.2", f"<{tag}> autoplays; it needs a visible pause control if it runs over 5 seconds", line)
        elif tag == "track" and self.open_media and a.get("kind", "subtitles") in ("captions", "subtitles"):
            self.open_media["track"] = True
        elif tag in ("arcgis-map", "arcgis-scene"):
            self.has_map = True
        elif tag == "calcite-label":
            self.calcite_label_depth += 1
            if a.get("for"):
                self.label_for.add(a["for"])
        elif tag in CALCITE_NEEDS_LABEL:
            named = a.get("label") or a.get("aria-label") or a.get("label-text")
            in_calcite_label = self.calcite_label_depth > 0 or (a.get("id") and a["id"] in self.label_for)
            if not (named or in_calcite_label):
                self.add("fail", "4.1.2", f'<{tag}> has no label attribute; a wrapping label does not reach inside it', line)

        if tag == "a" and "href" in a:
            self.open_named.append({"tag": "a", "attrs": a, "line": line, "text": ""})
        elif tag in ("button", "calcite-button"):
            self.open_named.append({"tag": tag, "attrs": a, "line": line, "text": ""})
        elif tag == "calcite-action":
            if not (a.get("text") or a.get("label")):
                self.add("fail", "4.1.2", "<calcite-action> has no text attribute (its accessible name)", line)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag == "style":
            self.in_style = False
        elif tag == "script":
            self.in_script = False
        elif tag == "label":
            self.label_depth = max(0, self.label_depth - 1)
        elif tag == "calcite-label":
            self.calcite_label_depth = max(0, self.calcite_label_depth - 1)
        elif tag in ("video", "audio") and self.open_media:
            if tag == "video" and not self.open_media["track"]:
                self.add("warn", "1.2.2", "<video> has no captions track; confirm captions are burned in or provided", self.open_media["line"])
            self.media.append(self.open_media)
            self.open_media = None
        self._close_named(tag)

    def _close_named(self, tag):
        if not self.open_named:
            return
        top = self.open_named[-1]
        if top["tag"] != tag:
            return
        self.open_named.pop()
        a = top["attrs"]
        name = (a.get("aria-label") or a.get("title") or a.get("label") or top["text"]).strip()
        name = re.sub(r"\s+", " ", name)
        if a.get("aria-labelledby"):
            return
        if not name:
            what = "link" if top["tag"] == "a" else "button"
            self.add("fail", "4.1.2" if what == "button" else "2.4.4",
                     f"{what} has no accessible name (icon only?); add text or aria-label", top["line"])
        elif top["tag"] == "a" and name.lower().strip(".:!") in VAGUE_LINKS:
            self.add("warn", "2.4.4", f'link text "{name}" does not say where it goes', top["line"])

    def handle_data(self, data):
        if self.in_title:
            self.title_text += data
        if self.in_style:
            self.styles[-1] += data
        if self.in_script:
            self.scripts[-1] += data
        for item in self.open_named:
            item["text"] += data

    # ---- whole page checks ---------------------------------------------
    def finish(self, path):
        if self.saw_html and not self.html_lang:
            self.add("fail", "3.1.1", '<html> has no lang attribute; use lang="en"', 1)
        if self.saw_html and not (self.title_text or "").strip():
            self.add("fail", "2.4.2", "page has no <title>", 1)
        # headings
        if self.headings:
            h1s = [ln for lv, ln in self.headings if lv == 1]
            if not h1s and self.saw_html:
                self.add("warn", "1.3.1", "no <h1>; the page should have one main heading", self.headings[0][1])
            prev = None
            for lv, ln in self.headings:
                if prev is not None and lv > prev + 1:
                    self.add("warn", "1.3.1", f"heading jumps from h{prev} to h{lv}", ln)
                prev = lv
        # labels
        for tag, a, line, wrapped in self.controls:
            if wrapped or a.get("aria-label") or a.get("aria-labelledby") or a.get("title"):
                continue
            if a.get("id") and a["id"] in self.label_for:
                continue
            hint = " (placeholder is not a label)" if a.get("placeholder") else ""
            self.add("fail", "1.3.1", f'<{tag} {("type=" + a["type"] + " ") if a.get("type") else ""}id="{a.get("id", "")}"> has no label{hint}', line)
        # ids
        referenced = {r for r, _, _ in self.labelledby_refs} | self.label_for
        for i, lines in self.ids.items():
            if len(lines) > 1:
                level = "fail" if i in referenced else "warn"
                self.add(level, "1.3.1", f'id "{i}" is used {len(lines)} times' + (" and is referenced by a label or ARIA attribute" if level == "fail" else ""), lines[1])
        for ref, line, attr in self.labelledby_refs:
            if ref not in self.ids and attr != "aria-controls":
                self.add("warn", "4.1.2", f'{attr} points to "{ref}", which is not in this file (fine if script creates it)', line)
        if self.saw_html and not self.has_main:
            self.add("warn", "2.4.1", "no <main> landmark; add one so keyboard and screen reader users can skip the header", 1)
        # scripts: charts and maps need text alternatives
        js = "\n".join(self.scripts)
        n_plotly = len(re.findall(r"Plotly\.(newPlot|react)\s*\(", js))
        if n_plotly:
            self.add("manual", "1.1.1", f"{n_plotly} Plotly chart call(s): each chart container needs role=\"img\" with an aria-label that states the finding, plus a data table or text summary; set config displayModeBar to keep the toolbar keyboard reachable or hide it", 1)
        if self.has_map or re.search(r"new\s+(MapView|SceneView)\s*\(", js):
            self.add("manual", "1.1.1", "ArcGIS map: give the view container an aria-label, and give the same information in a table, list, or text for people who cannot use the map", 1)
        if re.search(r"(createGrid|new\s+agGrid\.Grid)\s*\(", js):
            self.add("manual", "4.1.2", "AG Grid: set an aria-label on the grid container, keep ensureDomOrder true, and tab through headers and filters", 1)


# ---- CSS: custom properties, focus outlines, contrast ------------------
RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
DECL = re.compile(r"([-\w]+)\s*:\s*([^;]+)")
VAR = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^)]+))?\)")
HEXVAL = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")


def strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def parse_rules(css):
    out = []
    for sel, body in RULE.findall(strip_comments(css)):
        decls = {k.strip().lower(): v.strip() for k, v in DECL.findall(body)}
        out.append((sel.strip(), decls))
    return out


def resolve(value, props, depth=0):
    if depth > 10:
        return value
    def sub(m):
        name, fallback = m.group(1), m.group(2)
        if name in props:
            return resolve(props[name], props, depth + 1)
        return fallback or m.group(0)
    return VAR.sub(sub, value)


def first_hex(value):
    m = HEXVAL.search(value or "")
    return m.group(0) if m else None


def css_findings(css_text, source, line_of=None):
    findings = []
    rules = parse_rules(css_text)
    props = {}
    for sel, decls in rules:
        if sel.startswith(":root") or sel in ("html", "body") or sel.startswith("[data-brand"):
            for k, v in decls.items():
                if k.startswith("--") and k not in props:
                    props[k] = v
    focus_visible_styled = any(":focus" in s and ("outline" in d or "box-shadow" in d) and
                               not re.match(r"^(none|0)\b", d.get("outline", "x"))
                               for s, d in rules)
    for sel, decls in rules:
        ol = decls.get("outline", "") or decls.get("outline-style", "")
        replaced = any(k.startswith(("border", "box-shadow", "background", "text-decoration")) for k in decls)
        if ":focus" in sel and re.match(r"^(none|0)\b", ol):
            if replaced:
                findings.append(Finding("warn", "2.4.7", 0, f"{source}: `{sel}` swaps the focus outline for a border, shadow, or background change; confirm the change is easy to see (3:1 against the unfocused state is the safe bar)"))
            elif not focus_visible_styled:
                findings.append(Finding("fail", "2.4.7", 0, f"{source}: `{sel}` removes the focus outline and nothing replaces it"))
            else:
                findings.append(Finding("warn", "2.4.7", 0, f"{source}: `{sel}` removes the focus outline; confirm a :focus-visible style covers the same elements"))
        fg = first_hex(resolve(decls.get("color", ""), props))
        bg = first_hex(resolve(decls.get("background-color", "") or decls.get("background", ""), props))
        if fg and bg:
            r = ratio(fg, bg)
            if r < 3.0:
                findings.append(Finding("fail", "1.4.3", 0, f"{source}: `{sel}` text {fg} on {bg} is {r:.2f}:1 (needs 4.5:1, or 3:1 for large text)"))
            elif r < 4.5:
                findings.append(Finding("warn", "1.4.3", 0, f"{source}: `{sel}` text {fg} on {bg} is {r:.2f}:1; passes only for large text (24 px, or 18.66 px bold)"))
    return findings


def inline_style_findings(styles):
    out = []
    for style, line in styles:
        d = {k.strip().lower(): v.strip() for k, v in DECL.findall(style)}
        fg, bg = first_hex(d.get("color")), first_hex(d.get("background-color") or d.get("background"))
        if fg and bg:
            r = ratio(fg, bg)
            if r < 4.5:
                out.append(Finding("fail" if r < 3 else "warn", "1.4.3", line,
                                   f"inline style text {fg} on {bg} is {r:.2f}:1"))
    return out


def scan_file(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    s = Scanner()
    try:
        s.feed(text)
        s.close()
    except Exception as exc:  # malformed markup should not stop a folder scan
        s.add("warn", "-", f"parser stopped early: {exc}")
    s.finish(path)
    findings = list(s.findings)
    css_sources = [("<style>", c) for c in s.styles]
    base = os.path.dirname(path)
    for href in s.stylesheets:
        if href.startswith(("http:", "https:", "//")):
            continue
        local = os.path.normpath(os.path.join(base, href.split("?")[0]))
        if os.path.isfile(local):
            with open(local, encoding="utf-8", errors="replace") as fh:
                css_sources.append((os.path.relpath(local, base), fh.read()))
    seen = set()
    for src, css in css_sources:
        for f in css_findings(css, src):
            key = (f.sc, f.msg)
            if key not in seen:
                seen.add(key)
                findings.append(f)
    findings.extend(inline_style_findings(s.inline_style_attrs))
    return findings


def iter_files(paths):
    for p in paths:
        if os.path.isfile(p):
            yield p
            continue
        for root, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for f in files:
                if f.lower().endswith((".html", ".htm")):
                    yield os.path.join(root, f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--fail-on", choices=["fail", "warn"], default="fail")
    ap.add_argument("--no-manual", action="store_true", help="leave out the manual check reminders")
    args = ap.parse_args()

    results = {}
    for path in iter_files(args.paths):
        fs = scan_file(path)
        if args.no_manual:
            fs = [f for f in fs if f.level != "manual"]
        results[path] = fs

    counts = {"fail": 0, "warn": 0, "manual": 0}
    for fs in results.values():
        for f in fs:
            counts[f.level] = counts.get(f.level, 0) + 1

    if args.json:
        print(json.dumps({"counts": counts, "files": {p: [f.as_dict() for f in fs] for p, fs in results.items()}}, indent=2))
    else:
        order = {"fail": 0, "warn": 1, "manual": 2}
        for path, fs in results.items():
            if not fs:
                continue
            print(f"\n{path}")
            for f in sorted(fs, key=lambda f: (order.get(f.level, 3), f.line)):
                loc = f"line {f.line}" if f.line else "css"
                print(f"  {f.level.upper():6} {f.sc:6} {loc:9} {f.msg}")
        print(f"\n{len(results)} file(s): {counts['fail']} failures, {counts['warn']} warnings, {counts['manual']} manual checks")
        print("Static scan only. Run axe-core on the rendered page and do the keyboard and zoom checks before calling a page conformant.")

    bad = counts["fail"] + (counts["warn"] if args.fail_on == "warn" else 0)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
