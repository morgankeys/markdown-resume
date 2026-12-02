# Agent context

`Published/` holds the public resume copies the portfolio site links to, e.g. `Published/Design/mkeys_resume_2026.pdf` on `main`. Only `make -f src/Makefile publish` (the export script's `--publish` flag) writes there, and publishing is always the owner's deliberate decision: you can run it, but don't commit changes to `Published/` unless asked. Ordinary exports go to the ignored `Export/` folder.

The public URL comes from the resume's Markdown filename in `src/resumes/` and its YAML `output-filename`. Don't rename those files, change `output-filename`, or move or rename `Published/` or its subfolders unless asked, and say that the link will break if you do. See the README section "Publishing".
