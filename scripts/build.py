#!/usr/bin/env python3
"""Build the SEM 3 Study Hub static site from the markdown sources.

Parses the six syllabus-analysis files into structured JSON (for the index,
subject pages and interactive checklists) and converts every unit-notes file
to HTML with math placeholders that the client-side renderer fills in.

Usage:  /tmp/mdvenv/bin/python scripts/build.py
"""
import json
import re
import sys
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
STUDY = ROOT.parent
ANALYSIS_DIR = STUDY / "Syllabus Analysis Sem3"
NOTES_DIR = STUDY / "SEM 3 Notes"
DIST = ROOT / "dist"
PAGES = DIST / "pages"
CONTENT = DIST / "content"

# folder name in "SEM 3 Notes" -> analysis file
SUBJECT_MAP = {
    "Data Structures & Algorithms": "sem3_dsa_analysis.md",
    "Python Programming": "sem3_python_analysis.md",
    "Database Management System": "sem3_dbms_analysis.md",
    "Engineering Mathematics": "sem3_math_analysis.md",
    "Computer Organization & Microprocessors": "sem3_co_mp_analysis.md",
    "Cyber Security": "sem3_cyber_security_analysis.md",
}

# short display names / subject accents
SUBJECT_META = {
    "Data Structures & Algorithms": ("DSA", "DSA"),
    "Python Programming": ("Python", "PY"),
    "Database Management System": ("DBMS", "DB"),
    "Engineering Mathematics": ("Maths", "MA"),
    "Computer Organization & Microprocessors": ("COMORG", "CO"),
    "Cyber Security": ("CyberSec", "CS"),
}

md = markdown.Markdown(
    extensions=["tables", "fenced_code", "sane_lists"],
    output_format="html5",
)

MATH_PLACEHOLDER = "<span class=\"math-src\" data-math=\"{}\"></span>"


def protect_math(text):
    """Replace $...$ / $$...$$ spans with placeholders so markdown doesn't mangle them."""
    spans = []

    def repl(m):
        spans.append(m.group(0))
        return MATH_PLACEHOLDER.format(len(spans) - 1)

    # block math first, then inline
    text = re.sub(r"\$\$.+?\$\$", repl, text, flags=re.DOTALL)
    text = re.sub(r"\$[^$\n]+?\$", repl, text)
    return text, spans


def restore_math(html, spans):
    out = html
    for i, s in enumerate(spans):
        raw = s
        if raw.startswith("$$") and raw.endswith("$$"):
            inner = raw[2:-2]
            display = True
        else:
            inner = raw[1:-1]
            display = False
        inner = inner.strip()
        import html as _h
        esc = _h.escape(inner, quote=True)
        cls = "math-block" if display else "math-inline"
        token = f'<span class="{cls}" data-math="{esc}"></span>'
        out = out.replace(MATH_PLACEHOLDER.format(i), token)
    return out


def convert_notes(md_path):
    text = md_path.read_text(encoding="utf-8")
    prot, spans = protect_math(text)
    md.reset()
    html = md.convert(prot)
    return restore_math(html, spans)


def slugify(name):
    s = name.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


# ---------- analysis parsing ----------

def parse_analysis(path):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    data = {"overview": {}, "objectives": [], "cos": [], "units": [],
            "distribution": [], "books": [], "sections": {}}

    # course code / name from overview table
    for line in lines:
        m = re.match(r"\|\s*\*\*(Course Code|Course Name)\*\*\s*\|\s*(.+?)\s*\|", line)
        if m:
            data["overview"][m.group(1)] = m.group(2).strip()

    # current section tracking
    current_unit = None
    current_list_key = None  # 'objectives' | 'cos'
    in_section = None
    section_buf = {}

    unit_re = re.compile(r"^###\s*Unit\s*(\d+):\s*(.+?)\s*(?:\((\d+)\s*Hours?\))?\s*$")
    h2_re = re.compile(r"^##\s*(\d+)\.\s*(.+?)\s*$")

    i = 0
    while i < len(lines):
        line = lines[i]
        m2 = h2_re.match(line)
        mu = unit_re.match(line)
        if m2:
            title = m2.group(2).strip()
            num = m2.group(1)
            in_section = title
            section_buf[in_section] = []
            current_unit = None
            current_list_key = None
            # special sections
            if title.startswith("Course Objectives"):
                current_list_key = "objectives"
            elif title.startswith("Course Outcomes"):
                current_list_key = "cos"
            i += 1
            continue
        if mu:
            current_unit = {
                "num": int(mu.group(1)),
                "title": mu.group(2).strip(),
                "hours": int(mu.group(3)) if mu.group(3) else None,
                "topics_md": [],
                "weightage": None,
                "difficulty": None,
                "importance": None,
            }
            data["units"].append(current_unit)
            current_list_key = None
            in_section = None
            i += 1
            continue

        if current_unit is not None:
            # capture weightage / difficulty / importance (these end the topic block)
            mw = re.match(r"\*\*Weightage:\*\*\s*(.+)", line)
            md_ = re.match(r"\*\*Difficulty Level:\*\*\s*(.+)", line)
            mi = re.match(r"\*\*Importance:\*\*\s*(.+)", line)
            if mw or md_ or mi:
                if mw:
                    current_unit["weightage"] = mw.group(1).strip()
                if md_:
                    current_unit["difficulty"] = md_.group(1).strip()
                if mi:
                    current_unit["importance"] = mi.group(1).strip()
                current_unit["_topics_done"] = True
                i += 1
                continue
            # topics: collect bullet lines / bold sub-headers until a meta line
            if not current_unit.get("_topics_done"):
                if line.strip().startswith(("- ", "* ")) or line.startswith("**") or line.strip() == "":
                    current_unit["topics_md"].append(line)
            i += 1
            continue

        if current_list_key == "objectives":
            mo = re.match(r"^\d+\.\s+(.+)", line)
            if mo:
                data["objectives"].append(mo.group(1).strip())
            i += 1
            continue

        if current_list_key == "cos":
            mc = re.match(r"\|\s*\*\*(CO\d)\*\*\s*\|\s*(.+?)\s*\|", line)
            if mc:
                data["cos"].append({"co": mc.group(1), "desc": mc.group(2).strip()})
            i += 1
            continue

        # section buffer for strategy/distribution/books/checklist
        if in_section is not None:
            section_buf[in_section].append(line)
        i += 1

    # ---- distribution table ----
    dist_title = next((k for k in section_buf if k.startswith("Syllabus Distribution")), None)
    if dist_title:
        for line in section_buf[dist_title]:
            mrow = re.match(r"\|\s*([IVX]+)\s*\|\s*(.+?)\s*\|\s*(\d+)\s*\|\s*([\d.]+%)\s*\|\s*(.+?)\s*\|", line)
            if mrow and mrow.group(1) != "Total":
                data["distribution"].append({
                    "roman": mrow.group(1), "topic": mrow.group(2),
                    "hours": int(mrow.group(3)), "pct": mrow.group(4),
                    "stars": mrow.group(5).strip(),
                })

    # ---- books ----
    book_title = next((k for k in section_buf if k.startswith("Recommended Reference")), None)
    if book_title:
        for line in section_buf[book_title]:
            mbook = re.match(r"\|\s*(\d+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|", line)
            if mbook and mbook.group(1).isdigit():
                title = mbook.group(2).strip()
                # strip optional bold markers and markdown emphasis
                title = re.sub(r"\*\*(.+?)\*\*", r"\1", title)
                data["books"].append({
                    "n": int(mbook.group(1)), "title": title,
                    "author": mbook.group(3).strip(), "publisher": mbook.group(4).strip(),
                })

    # ---- checklist (section 9) ----
    check_title = next((k for k in section_buf if k.startswith("Quick Revision")), None)
    checklist = {}
    if check_title:
        cur_group = None
        for line in section_buf[check_title]:
            gh = re.match(r"^###\s*(.+)", line)
            if gh:
                cur_group = gh.group(1).strip()
                checklist[cur_group] = []
                continue
            cb = re.match(r"^-\s*\[\s*\]\s*(.+)", line)
            if cb and cur_group:
                checklist[cur_group].append(cb.group(1).strip())
    data["checklist"] = checklist

    # ---- strategy text sections (keep raw markdown for rendering) ----
    strat_title = next((k for k in section_buf if k.startswith("Analysis & Strategic")), None)
    if strat_title:
        stext, spans = protect_math("\n".join(section_buf[strat_title]))
        md.reset()
        data["strategy_html"] = restore_math(md.convert(stext), spans)

    cross_title = next((k for k in section_buf if k.startswith("Cross-Subject")), None)
    if cross_title:
        ctext = "\n".join(section_buf[cross_title])
        ctext, spans = protect_math(ctext)
        md.reset()
        data["cross_html"] = restore_math(md.convert(ctext), spans)

    # trim topics_md: strip trailing blank lines; drop internal flag
    for u in data["units"]:
        while u["topics_md"] and u["topics_md"][-1].strip() == "":
            u["topics_md"].pop()
        u.pop("_topics_done", None)
    return data


def clean_topic_html(md_lines):
    """Convert a unit's collected topic lines to HTML (topics_md already filtered)."""
    # drop the leading '**Topics Covered:**' label line and surrounding blanks
    lines = list(md_lines)
    while lines and lines[0].strip() == "":
        lines.pop(0)
    if lines and re.match(r"^\*\*topics covered:?\*\*:?\s*$", lines[0].strip(), re.IGNORECASE):
        lines.pop(0)
    while lines and lines[-1].strip() == "":
        lines.pop()
    # ensure a blank line before the first list item so markdown renders a <ul>
    if lines and lines[0].strip().startswith(("- ", "* ")):
        lines.insert(0, "")
    text = "\n".join(lines)
    prot, spans = protect_math(text)
    md.reset()
    html = md.convert(prot)
    return restore_math(html, spans)


FAVICON = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect width='32' height='32' fill='oklch(16%25 0.02 245)'/%3E"
    "%3Crect x='6' y='7' width='20' height='2.4' fill='oklch(93%25 0.008 245)'/%3E"
    "%3Crect x='6' y='13' width='14' height='2.4' fill='oklch(45%25 0.18 350)'/%3E"
    "%3Crect x='6' y='19' width='20' height='2.4' fill='oklch(93%25 0.008 245)'/%3E"
    "%3C/svg%3E"
)


def shell(title, body, *, root=".", desc="", extra_head=""):
    """Wrap content in the shared site chrome."""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="icon" type="image/svg+xml" href="{FAVICON}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@500;600&family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;1,6..72,400&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{root}vendor/katex/katex.min.css">
<link rel="stylesheet" href="{root}src/styles.css">
{extra_head}
</head>
<body>
<header class="topbar">
  <div class="wrap">
    <a class="wordmark" href="{root}index.html">SEM 3 Study Hub<span class="yr">2025-26</span></a>
    <nav class="topnav" aria-label="Primary">
      <a href="{root}index.html">Subjects</a>
      <a href="{root}index.html#search">Search</a>
      <a href="{root}index.html#checklist">Revision</a>
    </nav>
  </div>
</header>
<main>
{body}
</main>
<footer class="footer">
  <div class="wrap">
    <span>National Forensic Sciences University, B.Tech / M.Tech CSE (Cyber Security), Semester III</span>
    <span>Built from the course syllabus and unit notes. Session W.E.F. 2025-26.</span>
  </div>
</footer>
<script src="{root}vendor/katex/katex.min.js"></script>
<script src="{root}src/app.js"></script>
</body>
</html>"""


def build_subject_page(s, root):
    """Render one subject page (pre-rendered, no JS needed for content)."""
    parts = []
    parts.append('<section class="sheet"><div class="wrap">')
    parts.append(f'<h1>{s["name"]}</h1>')
    parts.append(f'<p class="lede">Course code {s["code"]}, Semester III. '
                 f'{len(s["units"])} units and '
                 f'{sum(u["hours"] or 0 for u in s["units"])} contact hours. '
                 f'Notes, syllabus weightage and a revision checklist for this course.</p>')
    parts.append('</div></section>')

    # units
    parts.append('<section class="wrap"><h2>Units</h2>')
    for u in s["units"]:
        stars = ""
        if u.get("difficulty"):
            stars = u["difficulty"].split("(")[0].strip()
        hrs = f'{u["hours"]} hrs' if u.get("hours") else ""
        parts.append(
            f'<a class="unit-row" href="{u["file"]}">'
            f'<span class="unit-num">U{u["num"]}</span>'
            f'<span class="unit-title">{u["title"]}</span>'
            f'<span class="unit-meta">{hrs} <span class="stars">{stars}</span></span>'
            f'</a>')
    parts.append('</section>')

    # objectives + outcomes
    if s["objectives"] or s["cos"]:
        parts.append('<section class="wrap two-col">')
        if s["objectives"]:
            parts.append('<div><h2>Course objectives</h2><ol>')
            for o in s["objectives"]:
                parts.append(f'<li>{o}</li>')
            parts.append('</ol></div>')
        if s["cos"]:
            parts.append('<div><h2>Course outcomes</h2><table><tbody>')
            for c in s["cos"]:
                parts.append(f'<tr><td class="num">{c["co"]}</td><td>{c["desc"]}</td></tr>')
            parts.append('</tbody></table></div>')
        parts.append('</section>')

    # distribution table
    if s["distribution"]:
        parts.append('<section class="wrap"><h2>Syllabus distribution</h2>')
        parts.append('<table><thead><tr><th>Unit</th><th>Topic</th>'
                     '<th class="num">Hours</th><th class="num">Share</th><th>Difficulty</th></tr></thead><tbody>')
        for d in s["distribution"]:
            parts.append(
                f'<tr><td>{d["roman"]}</td><td>{d["topic"]}</td>'
                f'<td class="num">{d["hours"]}</td><td class="num">{d["pct"]}</td>'
                f'<td class="stars">{d["stars"]}</td></tr>')
        parts.append('</tbody></table></section>')

    # strategy
    if s.get("strategy_html"):
        parts.append('<section class="wrap"><h2>Study strategy</h2>'
                     f'<div class="prose">{s["strategy_html"]}</div></section>')

    # checklist
    if s["checklist"]:
        parts.append('<section class="wrap" id="subject-checklist"><h2>Revision checklist</h2>')
        parts.append('<p class="check-progress" id="check-progress"></p>')
        parts.append('<div class="check-bar"><span id="check-bar-fill"></span></div>')
        gi = 0
        for group, items in s["checklist"].items():
            parts.append(f'<div class="check-group"><h4>{group}</h4>')
            for it in items:
                gi += 1
                cid = f'{s["slug"]}-c{gi}'
                parts.append(
                    f'<div class="check-item">'
                    f'<input type="checkbox" id="{cid}" data-check="{cid}">'
                    f'<label for="{cid}">{it}</label></div>')
            parts.append('</div>')
        parts.append('</section>')

    # books
    if s["books"]:
        parts.append('<section class="wrap"><h2>Reference books</h2>')
        parts.append('<table><thead><tr><th class="num">#</th><th>Title</th>'
                     '<th>Author</th><th>Publisher</th></tr></thead><tbody>')
        for b in s["books"]:
            parts.append(f'<tr><td class="num">{b["n"]}</td><td>{b["title"]}</td>'
                         f'<td>{b["author"]}</td><td>{b["publisher"]}</td></tr>')
        parts.append('</tbody></table></section>')

    if s.get("cross_html"):
        parts.append('<section class="wrap"><h2>Cross-subject relevance</h2>'
                     f'<div class="prose">{s["cross_html"]}</div></section>')

    return "\n".join(parts)


def build_index(subjects):
    parts = []
    parts.append('<section class="sheet"><div class="wrap">')
    parts.append('<h1>Six subjects,<br>one study desk.</h1>')
    parts.append('<p class="lede">Semester III, B.Tech / M.Tech CSE (Cyber Security). '
                 'Every unit of notes, the syllabus weightage, and a revision checklist '
                 'that remembers where you left off. Search across all of it from here.</p>')
    parts.append('</div></section>')

    # search
    parts.append('<section class="wrap" id="search">')
    parts.append('<div class="searchbox"><input id="q" type="search" '
                 'placeholder="Search subjects, units, topics…" autocomplete="off" '
                 'aria-label="Search the study hub"></div>')
    parts.append('<div class="search-results" id="search-results" aria-live="polite"></div>')
    parts.append('</section>')

    # subject grid
    parts.append('<section class="wrap"><h2>Subjects</h2>')
    parts.append('<div class="subject-grid">')
    for s in subjects:
        hours = sum(u["hours"] or 0 for u in s["units"])
        parts.append(
            f'<a class="subject" href="{s["slug"]}.html">'
            f'<span class="subject-tag">{s["tag"]}</span>'
            f'<h3>{s["name"]}</h3>'
            f'<span class="subject-code">{s["code"]}</span>'
            f'<span class="subject-units">{len(s["units"])} units, {hours} contact hours</span>'
            f'<span class="subject-go">Open notes</span>'
            f'</a>')
    parts.append('</div></section>')

    # all checklists across subjects (the #checklist anchor)
    parts.append('<section class="wrap" id="checklist"><h2>Revision checklists</h2>')
    parts.append('<p class="lede">Tick items as you revise. Progress is saved in this browser.</p>')
    for s in subjects:
        if not s["checklist"]:
            continue
        parts.append(f'<h3 style="margin-top:var(--space-4)">{s["name"]}</h3>')
        gi = 0
        for group, items in s["checklist"].items():
            parts.append(f'<div class="check-group"><h4>{group}</h4>')
            for it in items:
                gi += 1
                cid = f'{s["slug"]}-c{gi}'
                parts.append(
                    f'<div class="check-item">'
                    f'<input type="checkbox" id="{cid}" data-check="{cid}">'
                    f'<label for="{cid}">{it}</label></div>')
            parts.append('</div>')
    parts.append('</section>')

    return "\n".join(parts)


def main():
    if DIST.exists():
        import shutil
        shutil.rmtree(DIST)
    PAGES.mkdir(parents=True, exist_ok=True)
    CONTENT.mkdir(parents=True, exist_ok=True)
    (DIST / "src").mkdir(parents=True, exist_ok=True)
    (DIST / "vendor").mkdir(parents=True, exist_ok=True)

    # copy static assets into dist
    import shutil as _sh
    _sh.copy2(ROOT / "src" / "styles.css", DIST / "src" / "styles.css")
    _sh.copy2(ROOT / "src" / "app.js", DIST / "src" / "app.js")
    _sh.copytree(ROOT / "vendor" / "katex", DIST / "vendor" / "katex", dirs_exist_ok=True)

    subjects = []
    all_units_index = []

    for folder, analysis_file in SUBJECT_MAP.items():
        subject_dir = NOTES_DIR / folder
        if not subject_dir.exists():
            print(f"!! missing notes dir: {subject_dir}", file=sys.stderr)
            continue
        analysis_path = ANALYSIS_DIR / analysis_file
        analysis = parse_analysis(analysis_path)

        slug = slugify(folder)
        short, tag = SUBJECT_META[folder]

        unit_files = sorted((subject_dir / "Units").glob("*.md"))
        units = []
        for uf in unit_files:
            mnum = re.match(r"Unit\s*(\d+)", uf.name)
            unum = int(mnum.group(1)) if mnum else None
            title = uf.stem
            title = re.sub(r"^Unit\s*\d+\s*[-–—]\s*", "", title).strip()
            notes_html = convert_notes(uf)
            out_name = f"{slug}-unit{unum}.html"
            # wrap notes in the site shell (relative root from pages/ -> ../)
            page = shell(
                f"Unit {unum}: {title}, {analysis['overview'].get('Course Name', folder)}",
                f'<section class="wrap">'
                f'<p class="backlink"><a href="../{slug}.html">Back to '
                f'{analysis["overview"].get("Course Name", folder)}</a></p>'
                f'<div class="prose">{notes_html}</div></section>',
                root="../", desc=f"{title} notes for {analysis['overview'].get('Course Name', folder)}")
            (PAGES / out_name).write_text(page, encoding="utf-8")
            units.append({
                "num": unum, "title": title, "file": f"pages/{out_name}",
                "words": len(re.sub(r"<[^>]+>", " ", notes_html).split()),
            })
            all_units_index.append({
                "subject": folder, "subject_slug": slug, "unit": unum,
                "title": title, "href": f"pages/{out_name}",
            })

        ana_units_by_num = {u["num"]: u for u in analysis["units"]}
        for u in units:
            au = ana_units_by_num.get(u["num"])
            if au:
                u["hours"] = au["hours"]
                u["weightage"] = au["weightage"]
                u["difficulty"] = au["difficulty"]
                u["importance"] = au["importance"]
                u["topics_html"] = clean_topic_html(au["topics_md"])
            else:
                u["hours"] = None

        subjects.append({
            "folder": folder,
            "name": analysis["overview"].get("Course Name", folder),
            "code": analysis["overview"].get("Course Code", ""),
            "slug": slug, "short": short, "tag": tag,
            "objectives": analysis["objectives"],
            "cos": analysis["cos"],
            "units": units,
            "distribution": analysis["distribution"],
            "books": analysis["books"],
            "checklist": analysis["checklist"],
            "strategy_html": analysis.get("strategy_html", ""),
            "cross_html": analysis.get("cross_html", ""),
        })

    # manifest (search index source)
    manifest = {"subjects": subjects, "units": all_units_index,
                "generated": "2025-26 session"}
    (CONTENT / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    # subject pages
    for s in subjects:
        body = build_subject_page(s, root="")
        page = shell(s["name"], body, root="",
                     desc=f"{s['name']} ({s['code']}) notes, syllabus and revision checklist")
        (DIST / f"{s['slug']}.html").write_text(page, encoding="utf-8")

    # index
    index_page = shell("SEM 3 Study Hub", build_index(subjects), root="",
                       desc="Semester 3 study hub: notes, syllabus analysis and revision checklists")
    (DIST / "index.html").write_text(index_page, encoding="utf-8")

    print(f"built {len(subjects)} subjects, {len(all_units_index)} unit pages")
    for s in subjects:
        print(f"  {s['code'] or '----':14} {s['name']:40} {len(s['units'])} units, "
              f"{len(s['checklist'])} checklist groups, {len(s['books'])} books")


if __name__ == "__main__":
    main()