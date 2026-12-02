"""Build a temporary Pandoc Word reference using only a JSON theme and stdlib."""
from io import BytesIO
import json
import re
import subprocess
from xml.etree import ElementTree as ET
from zipfile import ZipFile

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
ET.register_namespace('w', W)
def tag(name):
    return f'{{{W}}}{name}'

def set_element(parent, name, **attrs):
    node = parent.find(tag(name))
    if node is None:
        node = ET.SubElement(parent, tag(name))
    node.attrib.clear()
    node.attrib.update({tag(k): str(v) for k, v in attrs.items()})
    return node

def properties(parent, name):
    node = parent.find(tag(name))
    return node if node is not None else ET.SubElement(parent, tag(name))

def apply(style, values):
    link = style.find(tag('link'))
    if link is not None:
        style.remove(link)
    run = properties(style, 'rPr')
    paragraph = properties(style, 'pPr')
    # Remove built-in theme fonts, sizes, colors and letter spacing before applying our values.
    # Pandoc's Subtitle carries character spacing and a list-level setting that the theme does not use.
    for name in ('rFonts', 'sz', 'szCs', 'color', 'b', 'bCs', 'i', 'iCs', 'spacing', 'kern'):
        node = run.find(tag(name))
        if node is not None:
            run.remove(node)
    numbering = paragraph.find(tag('numPr'))
    if numbering is not None:
        paragraph.remove(numbering)
    set_element(run, 'rFonts', ascii=values['font'], hAnsi=values['font'], eastAsia=values['font'], cs=values['font'])
    for name in ('sz', 'szCs'):
        set_element(run, name, val=round(values['size_pt'] * 2))
    color = values['color'].lstrip('#')
    if not re.fullmatch('[0-9a-fA-F]{6}', color):
        raise ValueError(f'Expected six-digit hex color, got {values["color"]!r}')
    set_element(run, 'color', val=color.upper())
    for name in ('b', 'bCs'):
        set_element(run, name, val=int(values.get('bold', False)))
    for name in ('i', 'iCs'):
        set_element(run, name, val=0)
    set_element(paragraph, 'spacing', before=round(values['space_before_pt'] * 20), after=round(values['space_after_pt'] * 20), line=round(values['line_spacing'] * 240), lineRule='auto')
    set_element(paragraph, 'jc', val='left')
    set_element(paragraph, 'ind', left=0, right=0, firstLine=0)
    set_element(paragraph, 'keepNext', val=int(values.get('keep_with_next', False)))
    set_element(paragraph, 'pageBreakBefore', val=0)

def finalize_docx(path, theme_path):
    """Pin bullet glyphs to the body font and confirm the YAML title became the Title paragraph."""
    font = json.loads(theme_path.read_text())['body']['font']
    with ZipFile(path) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    # Pandoc writes a plain U+2022 bullet with no font. LibreOffice then draws it from
    # OpenSymbol, which puts private-use U+F0B7 in the PDF text layer and confuses ATS parsers.
    numbering = ET.fromstring(files['word/numbering.xml'])
    for level in numbering.iter(tag('lvl')):
        fmt = level.find(tag('numFmt'))
        if fmt is not None and fmt.get(tag('val')) == 'bullet':
            # Newer Pandoc writes U+F0B7 for the Symbol font, which has no glyph in a text font.
            set_element(level, 'lvlText', val='•')
            set_element(properties(level, 'rPr'), 'rFonts', ascii=font, hAnsi=font, cs=font, hint='default')
            # Pandoc indents bullet text 0.5 in per level; 0.25 in keeps more words per line.
            depth = int(level.get(tag('ilvl'), 0)) + 1
            set_element(properties(level, 'pPr'), 'ind', left=360 * depth, hanging=240)
    files['word/numbering.xml'] = ET.tostring(numbering, encoding='utf-8', xml_declaration=True)
    # Fail loudly if front matter was printed as body text instead of read as metadata.
    paragraphs = ET.fromstring(files['word/document.xml']).iter(tag('p'))
    texts = []
    for paragraph in paragraphs:
        style = paragraph.find(f'{tag("pPr")}/{tag("pStyle")}')
        texts.append((style.get(tag('val')) if style is not None else None, ''.join(t.text or '' for t in paragraph.iter(tag('t')))))
    if not texts or texts[0][0] != 'Title':
        raise RuntimeError('Resume must start with a YAML title; the name did not render as the Title style')
    leaked = [text for _, text in texts if re.match(r'\s*(title|subtitle|lang)\s*:', text)]
    if leaked:
        raise RuntimeError(f'YAML front matter leaked into the document body: {leaked[0]!r}')
    with ZipFile(path, 'w') as archive:
        for name, content in files.items():
            archive.writestr(name, content)

def build_reference(pandoc, theme_path, output):
    theme = json.loads(theme_path.read_text())
    base = subprocess.check_output([pandoc, '--print-default-data-file=reference.docx'])
    with ZipFile(BytesIO(base)) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    fonts = ET.fromstring(files['word/fontTable.xml'])
    for font in {theme['body']['font']} | {v['font'] for v in theme.values() if isinstance(v, dict) and 'font' in v}:
        if not any(f.get(tag('name')) == font for f in fonts):
            item = ET.SubElement(fonts, tag('font'), {tag('name'): font})
            set_element(item, 'family', val='swiss')
            set_element(item, 'pitch', val='variable')
    # Do not embed Arial Black here. Pandoc copies the embed relationship into the
    # exported document and drops the font file, and LibreOffice then refuses to open it.
    # export.py loads styles/fonts/ into LibreOffice's profile, which subsets it into the PDF instead.
    # Pandoc's template points document defaults and unused styles at theme fonts (Aptos in
    # Pandoc 3.9, Calibri/Cambria before). Pages then reports them missing. Use the body font.
    theme_xml = files['word/theme/theme1.xml'].decode('utf-8')
    replaced = set()
    def body_font(match):
        replaced.add(match.group(2))
        return f'{match.group(1)}<a:latin typeface="{theme["body"]["font"]}"/>'
    theme_xml = re.sub(r'(<a:(?:major|minor)Font>\s*)<a:latin typeface="([^"]*)"[^>]*/>', body_font, theme_xml)
    files['word/theme/theme1.xml'] = theme_xml.encode('utf-8')
    for font in list(fonts):
        if font.get(tag('name')) in replaced - {theme['body']['font']}:
            fonts.remove(font)
    files['word/fontTable.xml'] = ET.tostring(fonts, encoding='utf-8', xml_declaration=True)
    styles = ET.fromstring(files['word/styles.xml'])
    by_id = {s.get(tag('styleId')): s for s in styles.findall(tag('style'))}
    groups = {'Normal': {}, 'BodyText': {}, 'FirstParagraph': {}, 'Title': theme['title'], 'Subtitle': theme.get('subtitle', {}), 'Heading1': theme['section_heading'], 'Heading2': theme['job_heading'], 'Heading3': theme.get('subheading', theme['job_heading']), 'Compact': theme['bullets']}
    for name, overrides in groups.items():
        values = dict(theme['body'], **overrides)
        values['keep_with_next'] = name in ('Title', 'Subtitle', 'Heading1', 'Heading2', 'Heading3')
        apply(by_id[name], values)
    hyperlink = properties(by_id['Hyperlink'], 'rPr')
    color = theme['links']['color'].lstrip('#')
    if not re.fullmatch('[0-9a-fA-F]{6}', color):
        raise ValueError('Invalid link color')
    set_element(hyperlink, 'color', val=color.upper())
    set_element(hyperlink, 'u', val='single' if theme['links']['underline'] else 'none')
    document = ET.fromstring(files['word/document.xml'])
    section = document.find('.//' + tag('sectPr'))
    page = theme['page']
    set_element(section, 'pgSz', w=round(page['width_in'] * 1440), h=round(page['height_in'] * 1440))
    set_element(section, 'pgMar', **{side: round(page[f'margin_{side}_in'] * 1440) for side in ('top', 'bottom', 'left', 'right')}, header=720, footer=720, gutter=0)
    # ElementTree drops unused prefix declarations; remove compatibility hints
    # that could refer to those prefixes after serialization.
    for root in (styles, document):
        for element in root.iter():
            element.attrib.pop('{http://schemas.openxmlformats.org/markup-compatibility/2006}Ignorable', None)
    files['word/styles.xml'] = ET.tostring(styles, encoding='utf-8', xml_declaration=True)
    files['word/document.xml'] = ET.tostring(document, encoding='utf-8', xml_declaration=True)
    with ZipFile(output, 'w') as archive:
        for name, content in files.items():
            archive.writestr(name, content)
