# SEM 3 Study Hub

A static study site for Semester III of the B.Tech / M.Tech CSE (Cyber Security)
programme at National Forensic Sciences University. It gathers the unit notes,
syllabus weightage and revision checklists for six subjects into one place, with
client-side search, KaTeX maths rendering and checklists that remember your
progress between visits. No framework, no backend, plain HTML and vanilla JS.

The published site lives in `dist/`. Serve that directory or open `index.html`.

## Layout

- `dist/` the generated site: index, 6 subject pages, 30 unit pages
- `src/` `styles.css` and `app.js` (search, checklist persistence, math rendering)
- `scripts/build.py` regenerates `dist/` from the markdown sources
- `vendor/katex/` vendored KaTeX so maths renders offline

## Rebuilding

The build reads the course notes from two directories that sit beside this repo
and are not included in it:

- `../SEM 3 Notes/`
- `../Syllabus Analysis Sem3/`

With those in place, run `python3 scripts/build.py` from this directory. It
wipes `dist/` and regenerates everything. Python 3 only, no dependencies.
