# Markdown resume

Edit resumes as Markdown in `src/resumes/`, then export Word and PDF copies with shared styling. Publishing a copy for the portfolio site is a separate, deliberate step.

## Layout

- `src/resumes/`: one Markdown file per resume version or tailored application, e.g. `design.md`.
- `src/scripts/`, `src/styles/`, `src/Makefile`: the export engine and its theme.
- `Published/`: the tracked public copies the portfolio site links to. Changed only by `publish`.
- `Export/`: local exports. Ignored by git.
- `Reference/`: case studies and supporting material; not exported.
- Git tracks the editing history of each Markdown version.

## Export (preview)

Requires Python 3.9+, Pandoc (`brew install pandoc`), and LibreOffice. In Codex, the export script automatically uses the bundled LibreOffice. Elsewhere, put `soffice` on PATH or set `SOFFICE` to its executable path (on macOS, typically `/Applications/LibreOffice.app/Contents/MacOS/soffice`).

```sh
make -f src/Makefile export
```

Export one resume:

```sh
make -f src/Makefile export SOURCE=design
```

`SOURCE` is the resume's name in `src/resumes/` without `.md`, so `design` exports `src/resumes/design.md`. Leave it out to export every resume. Or run `python3 src/scripts/export.py design` directly; the script resolves paths from its own location, so it works from any directory.

Exported files are named from the YAML `output-filename` in the resume's front matter (for `design.md`, `mkeys_resume_2026`), or from the Markdown filename if that key is missing. Each run writes every resume to a timestamped folder, `Export/<resume>/<output name> - <timestamp>/`, only after both the Word file and the PDF have been generated successfully. For example `Export/design/mkeys_resume_2026 - 2026-12-02_11-30-00-123456/`. Timestamps use America/Denver time and include microseconds to distinguish quick repeat runs. All resumes exported in one run share the same timestamp. Earlier generations are never overwritten.

All of `Export/` is ignored, so a preview export leaves `git status` clean.

## Publishing

Nothing publishes automatically. When you decide a version should go public, run:

```sh
make -f src/Makefile publish SOURCE=design
```

This does a normal export and also copies the files to `Published/<Resume>/`, where `<Resume>` is the Markdown filename with a capital first letter (`design.md` publishes to `Published/Design/`). Same-named files there are replaced. Check the PDF, then commit and push `Published/` to `main`.

Publish from a machine that has Arial and Arial Black installed (macOS includes both). The repo doesn't include them, because their licenses don't allow redistribution. The export finds this machine's installed copies in the usual font folders and hands them to LibreOffice for that run, because some LibreOffice builds, such as the one bundled with Codex, don't see system fonts and otherwise substitute Liberation Sans and Linux Libertine. If a theme font still can't be found, the export warns, and `publish` saves only the preview in `Export/`, leaves `Published/` unchanged and exits with an error. The faces are subset into the PDF, so the published file doesn't depend on the viewer's fonts.

The portfolio site should link to the published PDF on `main`. The repository is public, so this direct file URL serves whatever was last published there:

https://github.com/morgankeys/markdown-resume/raw/main/Published/Design/mkeys_resume_2026.pdf

The URL is built from `Published/<Resume>/<output name>.pdf` (any spaces in the name would be encoded as `%20`). Renaming the Markdown file or changing `output-filename` changes the URL and breaks the site's link. A new resume gets its own folder and its own URL. GitHub serves the file from the repository; it is not a separate CDN, and embedding the PDF in an iframe on another site may be blocked.

Markdown conventions: YAML `title` for your name, optional YAML `subtitle` for the headline under it, `#` for section headings, `##` for job or school headings, `###` for subheadings, `*` for bullets, and normal Markdown links and bold text. Blank lines separate paragraphs; extra blank lines do not add export spacing.

## Styling

Edit `src/styles/theme.json` in any text editor, save it, then rerun the export. No Word template editing is needed. The exporter generates a temporary DOCX style reference from this config on each run using Pandoc's built-in defaults. The old `src/styles/reference.docx` is no longer used.

- `body`: default font, size, color, line spacing, and paragraph spacing.
- `title`: your name.
- `subtitle`: the headline line under your name (YAML `subtitle`).
- `section_heading`: `#` headings (currently red `#CC0000`).
- `job_heading`: `##` job and school headings.
- `subheading`: `###` headings, such as the grouped earlier-experience entry. Defaults to `job_heading` if missing.
- `bullets`: bullet paragraph text and spacing. Bullet glyphs use the `body` font, so PDF text extraction yields a standard `•`.
- `links`: hyperlink color and underline.
- `page`: page dimensions and margins in inches.

The exporter always reads the YAML front matter as metadata and stops with an error if the name is not the Title paragraph or front-matter text appears in the body.

All text groups inherit unspecified properties from `body`. Sizes and paragraph spacing use points; `line_spacing` is a multiplier (e.g. `1.15`). Colors are six-digit hex strings such as `"#CC0000"`. Set `bold` to `true` or `false`. JSON does not allow comments or trailing commas.

For example, to make section headings blue with more space above them, change `section_heading.color` to `"#245B8F"` and `section_heading.space_before_pt` to `24`.

The source Google Doc used some manual blank paragraphs and direct formatting. This template preserves its core typography while expressing spacing through styles. PDF is generated from the exported DOCX, so both follow the same layout engine. Word or Google Docs may repaginate the DOCX when opened; the PDF is the fixed-layout version. Install the same fonts for consistent results across computers. Any `.ttf` or `.otf` files placed in `src/styles/fonts/` are loaded into LibreOffice for each export, so the PDF uses them even when LibreOffice can't see an installed copy. The folder is currently absent; only add fonts whose license allows redistribution, since this repository is public. If LibreOffice still cannot find a font named in `theme.json`, the export prints a warning and the PDF uses a substitute.
