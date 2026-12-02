#!/usr/bin/env python3
"""Export one resume or all role-folder resumes through Pandoc and LibreOffice."""
import argparse
from datetime import datetime
import json
import re
import sys
from zoneinfo import ZoneInfo
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from theme import build_reference, finalize_docx

ENGINE = Path(__file__).resolve().parents[1]
ROOT = ENGINE.parent.parent

def warn_substituted_fonts(pdf):
    """Tell the user (on stderr; stdout is the publish list) when LibreOffice swapped a theme font."""
    key = lambda name: re.sub('[^a-z0-9]', '', name.lower())
    theme = json.loads((ENGINE / 'styles/theme.json').read_text())
    wanted = {v['font'] for v in theme.values() if isinstance(v, dict) and 'font' in v}
    text = pdf.read_bytes().decode('latin-1')
    # Embedded faces look like /BaseFont/CAAAAA+ArialMT; drop the subset prefix.
    embedded = {key(name.split('+')[-1]) for name in re.findall(r'/BaseFont\s*/([^\s/<>\[\]()]+)', text)}
    found = set()
    for name in embedded:
        # Credit each embedded face to the longest matching theme font, so Arial Black does not count as Arial.
        matches = [font for font in wanted if name.startswith(key(font))]
        if matches:
            found.add(max(matches, key=len))
    for font in sorted(wanted - found):
        print(f'Warning: {font} is not installed where LibreOffice can see it; the PDF used a substitute font.', file=sys.stderr)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', nargs='?', help='Markdown path relative to the repository')
parser.add_argument('--publish', action='store_true', help='Write the stable copy to the tracked Export/Latest/ (CI only); otherwise it goes to the ignored Export/Preview/')
args = parser.parse_args()
pandoc = shutil.which('pandoc')
bundled = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/native/libreoffice-headless/libreoffice/LibreOfficeDev.app/Contents/MacOS/soffice'
soffice = os.environ.get('SOFFICE') or (str(bundled) if bundled.exists() else shutil.which('soffice'))
if not pandoc or not soffice:
    parser.exit(1, 'Requires Pandoc and LibreOffice. See README.md for setup.\n')
sources = [ROOT / args.source] if args.source else sorted(p for p in ROOT.glob('*/*.md') if p.parts[-2] not in {'Export', 'Reference', 'styles', 'scripts'})
if not sources:
    parser.exit(1, 'No resume Markdown files found.\n')
timestamp = datetime.now(ZoneInfo('America/Denver')).strftime('%Y-%m-%d_%H-%M-%S-%f')
for source in sources:
    source = source.resolve()
    if not source.is_file() or source.suffix.lower() != '.md' or not source.is_relative_to(ROOT):
        parser.exit(1, f'Invalid resume source: {source}\n')
    relative = source.relative_to(ROOT)
    if relative.parts[0] in {'Export', 'Reference', 'styles', 'scripts'} or len(relative.parts) < 2:
        parser.exit(1, 'Choose a resume inside a role folder.\n')
    record = ROOT / 'Export' / relative.parent / f'{source.stem} - {timestamp}'
    # Stable copy, overwritten every run; the timestamped folder is not. Export/Latest/ is the
    # tracked path the portfolio site links to, so only the publish workflow writes there.
    # Local runs use the ignored Export/Preview/ and leave the working tree clean.
    latest = ROOT / 'Export' / ('Latest' if args.publish else 'Preview') / relative.parent
    # Build in isolation so stale PDFs cannot be mistaken for a successful export.
    with tempfile.TemporaryDirectory(prefix='resume-export-') as temp:
        temp = Path(temp)
        reference = temp / 'reference.docx'
        build_reference(pandoc, ENGINE / 'styles/theme.json', reference)
        docx = temp / source.with_suffix('.docx').name
        # Keep stdout to the published paths. Pandoc and LibreOffice must not write there;
        # the publish workflow commits exactly the lines this script prints.
        # Name the reader explicitly so YAML front matter is always parsed as metadata
        # (title, subtitle, lang) and never printed, whatever the file extension or Pandoc defaults.
        subprocess.run([pandoc, '--from', 'markdown+yaml_metadata_block', str(source), '--reference-doc', str(reference), '-o', str(docx)], check=True, stdout=subprocess.DEVNULL)
        finalize_docx(docx, ENGINE / 'styles/theme.json')
        # LibreOffice also loads fonts from its profile's user/fonts folder. Supplying the bundled
        # faces there means the PDF uses them whether or not this machine has them installed.
        profile_fonts = temp / 'lo-profile' / 'user' / 'fonts'
        profile_fonts.mkdir(parents=True)
        for font in (ENGINE / 'styles/fonts').glob('*.[ot]tf'):
            shutil.copy2(font, profile_fonts / font.name)
        subprocess.run([soffice, '-env:UserInstallation=' + (temp / 'lo-profile').as_uri(), '--headless', '--convert-to', 'pdf:writer_pdf_Export', '--outdir', str(temp), str(docx)], check=True, stdout=subprocess.DEVNULL)
        pdf = docx.with_suffix('.pdf')
        if not pdf.exists() or pdf.stat().st_size == 0:
            raise RuntimeError('LibreOffice did not produce a PDF')
        warn_substituted_fonts(pdf)
        # Publish only completed generations. Never overwrite an earlier timestamped run.
        record.parent.mkdir(parents=True, exist_ok=True)
        record.mkdir(exist_ok=False)
        latest.mkdir(parents=True, exist_ok=True)
        for file in (docx, pdf):
            shutil.copy2(file, record / file.name)
            print((record / file.name).relative_to(ROOT))
            shutil.copy2(file, latest / file.name)
            print((latest / file.name).relative_to(ROOT))
