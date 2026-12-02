#!/usr/bin/env python3
"""Export one resume or every resume in src/resumes/ through Pandoc and LibreOffice."""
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

ENGINE = Path(__file__).resolve().parents[1]  # src/
ROOT = ENGINE.parent
RESUMES = ENGINE / 'resumes'

def output_name(source):
    """Filename stem for the exports: YAML `output-filename` if the front matter sets it, else the source stem."""
    match = re.match(r'---\s*\n(.*?)\n(?:---|\.\.\.)\s*\n', source.read_text(encoding='utf-8'), re.S)
    if match:
        found = re.search(r'^output-filename:\s*(.+?)\s*$', match.group(1), re.M)
        if found:
            name = found.group(1).strip('\'"').strip()
            if not name or re.search(r'[/\\:*?"<>|]', name):
                sys.exit(f'Invalid output-filename in {source.name}: {name!r}')
            return name
    return source.stem

def key(name):
    return re.sub('[^a-z0-9]', '', name.lower())

def theme_fonts():
    theme = json.loads((ENGINE / 'styles/theme.json').read_text())
    return {v['font'] for v in theme.values() if isinstance(v, dict) and 'font' in v}

# Where this machine's own fonts live. A LibreOffice that ignores system fonts (such as the
# bundled copy in Codex on macOS) otherwise falls back to Liberation Sans and Linux Libertine.
SYSTEM_FONT_DIRS = [
    Path('/System/Library/Fonts'), Path('/Library/Fonts'), Path.home() / 'Library/Fonts',
    Path('/usr/share/fonts'), Path('/usr/local/share/fonts'), Path.home() / '.fonts', Path.home() / '.local/share/fonts',
    Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts', Path(os.environ.get('LOCALAPPDATA', '')) / 'Microsoft/Windows/Fonts',
]
STYLE_SUFFIXES = ('', 'regular', 'mt', 'bold', 'boldmt', 'italic', 'italicmt', 'bolditalic', 'bolditalicmt', 'oblique', 'boldoblique')

def system_font_files(fonts, dirs=SYSTEM_FONT_DIRS):
    """Installed files for the theme fonts, e.g. Arial.ttf and Arial Bold.ttf for Arial, but not Arial Narrow.ttf."""
    wanted = {key(font) + suffix for font in fonts for suffix in STYLE_SUFFIXES}
    found = []
    for folder in dirs:
        if folder.is_dir():
            found += [f for f in folder.rglob('*') if f.suffix.lower() in ('.ttf', '.otf') and key(f.stem) in wanted]
    return found

def substituted_fonts(pdf):
    """Theme fonts LibreOffice could not find, so the PDF used a substitute instead."""
    wanted = theme_fonts()
    text = pdf.read_bytes().decode('latin-1')
    # Embedded faces look like /BaseFont/CAAAAA+ArialMT; drop the subset prefix.
    embedded = {key(name.split('+')[-1]) for name in re.findall(r'/BaseFont\s*/([^\s/<>\[\]()]+)', text)}
    found = set()
    for name in embedded:
        # Credit each embedded face to the longest matching theme font, so Arial Black does not count as Arial.
        matches = [font for font in wanted if name.startswith(key(font))]
        if matches:
            found.add(max(matches, key=len))
    return sorted(wanted - found)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', nargs='?', help='Resume name in src/resumes/, e.g. design for design.md (default: all)')
parser.add_argument('--publish', action='store_true', help='Also copy the finished files to the tracked Published/<Resume>/ folder, replacing what is there')
args = parser.parse_args()
pandoc = shutil.which('pandoc')
bundled = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/native/libreoffice-headless/libreoffice/LibreOfficeDev.app/Contents/MacOS/soffice'
soffice = os.environ.get('SOFFICE') or (str(bundled) if bundled.exists() else shutil.which('soffice'))
if not pandoc or not soffice:
    parser.exit(1, 'Requires Pandoc and LibreOffice. See README.md for setup.\n')
# Accept 'design', 'design.md' or 'src/resumes/design.md'; resumes only ever live in src/resumes/.
sources = [RESUMES / f'{Path(args.source).stem}.md'] if args.source else sorted(RESUMES.glob('*.md'))
if not sources:
    parser.exit(1, 'No resume Markdown files found.\n')
refused = []
timestamp = datetime.now(ZoneInfo('America/Denver')).strftime('%Y-%m-%d_%H-%M-%S-%f')
for source in sources:
    source = source.resolve()
    if not source.is_file():
        available = ', '.join(p.stem for p in sorted(RESUMES.glob('*.md'))) or 'none'
        parser.exit(1, f'No resume named {source.stem!r} in src/resumes/. Available: {available}\n')
    name = output_name(source)
    # Everything under Export/ is ignored: a timestamped history of previews.
    record = ROOT / 'Export' / source.stem / f'{name} - {timestamp}'
    # The tracked public copy. Written only when asked, so publishing is always a deliberate step.
    published = ROOT / 'Published' / source.stem.title()
    # Build in isolation so stale PDFs cannot be mistaken for a successful export.
    with tempfile.TemporaryDirectory(prefix='resume-export-') as temp:
        temp = Path(temp)
        reference = temp / 'reference.docx'
        build_reference(pandoc, ENGINE / 'styles/theme.json', reference)
        docx = temp / f'{name}.docx'
        # Pandoc and LibreOffice must not write to stdout;
        # stdout lists exactly the files this script wrote.
        # Name the reader explicitly so YAML front matter is always parsed as metadata
        # (title, subtitle, lang) and never printed, whatever the file extension or Pandoc defaults.
        subprocess.run([pandoc, '--from', 'markdown+yaml_metadata_block', str(source), '--reference-doc', str(reference), '-o', str(docx)], check=True, stdout=subprocess.DEVNULL)
        finalize_docx(docx, ENGINE / 'styles/theme.json')
        # LibreOffice also loads fonts from its profile's user/fonts folder. Supplying the bundled
        # faces there means the PDF uses them whether or not this machine has them installed.
        profile_fonts = temp / 'lo-profile' / 'user' / 'fonts'
        profile_fonts.mkdir(parents=True)
        # This machine's installed copies of the theme fonts go there too: they are only used to
        # build the PDF locally and never enter the repository. Copy only the contents: macOS
        # system fonts carry protected file flags that can't be set on the copy.
        for font in system_font_files(theme_fonts()) + list((ENGINE / 'styles/fonts').glob('*.[ot]tf')):
            shutil.copyfile(font, profile_fonts / font.name)
        subprocess.run([soffice, '-env:UserInstallation=' + (temp / 'lo-profile').as_uri(), '--headless', '--convert-to', 'pdf:writer_pdf_Export', '--outdir', str(temp), str(docx)], check=True, stdout=subprocess.DEVNULL)
        pdf = docx.with_suffix('.pdf')
        if not pdf.exists() or pdf.stat().st_size == 0:
            raise RuntimeError('LibreOffice did not produce a PDF')
        missing = substituted_fonts(pdf)
        for font in missing:
            print(f'Warning: {font} is not installed where LibreOffice can see it; the PDF used a substitute font.', file=sys.stderr)
        if missing and args.publish:
            # The preview is still saved below; only the public copy is held back.
            print('Not publishing: the PDF used substitute fonts. Install the fonts above and publish again.', file=sys.stderr)
            refused.append(source.stem)
        publish = args.publish and not missing
        # Publish only completed generations. Never overwrite an earlier timestamped run.
        record.parent.mkdir(parents=True, exist_ok=True)
        record.mkdir(exist_ok=False)
        targets = [record] + ([published] if publish else [])
        if publish:
            published.mkdir(parents=True, exist_ok=True)
        for file in (docx, pdf):
            for folder in targets:
                shutil.copy2(file, folder / file.name)
                print((folder / file.name).relative_to(ROOT))
if refused:
    sys.exit(f'Did not publish: {", ".join(refused)}')
