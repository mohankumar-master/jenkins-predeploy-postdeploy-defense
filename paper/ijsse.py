"""Builder for the IJSSE (IIETA) template: keeps the template's front-matter tables and section layout and generates the body."""
import json, re, zipfile, shutil, os, sys, struct
sys.path.insert(0, '/work7/paper'); import base
from base import omml, MC, esc, imath
TPL = '/mnt/user-data/uploads/172ca1a2-IJSSE_Template_1.docx'; ELS = json.load(open('/work8/paper/els.json'))
F = '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
def runs(t, sz=None, b=False, i=False):
    o = ''
    for p in re.split(r'(\$[^$]+\$|\*\*[^*]+\*\*|\*[^*]+\*|\^\{[^}]+\}|_\{[^}]+\})', t):
        if not p: continue
        if p[0] == '$' and len(p) > 2: o += imath(p[1:-1], sz, b); continue
        B, I, ex = b, i, ''
        if p.startswith('**'): p = p[2:-2]; B = True
        elif p.startswith('*') and len(p) > 2: p = p[1:-1]; I = True
        elif p.startswith('^{'): p = p[2:-1]; ex = '<w:vertAlign w:val="superscript"/>'
        elif p.startswith('_{'): p = p[2:-1]; ex = '<w:vertAlign w:val="subscript"/>'
        o += f'<w:r><w:rPr>{F}' + ('<w:b/>' if B else '') + ('<w:i/>' if I else '') + (f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>' if sz else '') + ex + f'</w:rPr><w:t xml:space="preserve">{esc(p)}</w:t></w:r>'
    return o
E_ = '<w:p><w:pPr><w:rPr><w:lang w:val="en-US"/></w:rPr></w:pPr></w:p>'
def P(t, first=False): return f'<w:p><w:pPr><w:ind w:firstLine="{0 if first else 202}"/><w:jc w:val="both"/></w:pPr>{runs(t)}</w:p>'
def H1(t): return E_ + f'<w:p><w:pPr><w:pStyle w:val="1"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="3"/></w:numPr><w:spacing w:before="0" w:after="0"/></w:pPr>{runs(t)}</w:p>' + E_
def H1n(t): return E_ + f'<w:p><w:pPr><w:pStyle w:val="1"/><w:spacing w:before="0" w:after="0"/></w:pPr>{runs(t)}</w:p>' + E_
def H2(t): return E_ + f'<w:p><w:pPr><w:keepNext/><w:spacing w:after="200"/><w:rPr><w:b/></w:rPr></w:pPr>{runs(t, b=True)}</w:p>'
def H3(t): return f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="200"/></w:pPr>{runs(t)}</w:p>'
def BUL(t): return f'<w:p><w:pPr><w:ind w:left="284" w:hanging="200"/><w:jc w:val="both"/></w:pPr>{runs(t)}</w:p>'
def EQ(tex, n):
    omml([tex]); m = base.sized(MC[tex])
    return (E_ + '<w:tbl><w:tblPr><w:tblW w:w="4950" w:type="dxa"/><w:tblBorders><w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/><w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/><w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/><w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/><w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/><w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/></w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr>'
            '<w:tblGrid><w:gridCol w:w="4334"/><w:gridCol w:w="616"/></w:tblGrid><w:tr><w:tc><w:tcPr><w:tcW w:w="4334" w:type="dxa"/><w:vAlign w:val="center"/></w:tcPr>'
            f'<w:p><w:pPr><w:jc w:val="left"/></w:pPr><m:oMathPara><m:oMathParaPr><m:jc m:val="left"/></m:oMathParaPr>{m}</m:oMathPara></w:p></w:tc>'
            f'<w:tc><w:tcPr><w:tcW w:w="616" w:type="dxa"/><w:vAlign w:val="center"/></w:tcPr><w:p><w:pPr><w:jc w:val="right"/></w:pPr>{runs(f"({n})")}</w:p></w:tc></w:tr></w:tbl>' + E_)
def CAPT(kind, n, text): return f'<w:p><w:pPr><w:keepNext/><w:jc w:val="center"/></w:pPr>{runs(f"{kind} {n}. ", b=True)}{runs(text)}</w:p>'
def TABLE(n, title, head, rows, widths, note=None, total=4950):
    s = sum(widths); W = [int(total * w / s) for w in widths]
    def cell(t, w, b=False, top=False, bot=False):
        br = ('<w:top w:val="single" w:sz="4" w:space="0" w:color="auto"/>' if top else '') + ('<w:bottom w:val="single" w:sz="4" w:space="0" w:color="auto"/>' if bot else '')
        return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>' + (f'<w:tcBorders>{br}</w:tcBorders>' if br else '') + '<w:vAlign w:val="center"/></w:tcPr>'
                f'<w:p><w:pPr><w:spacing w:before="10" w:after="10" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr>{runs(str(t), sz=18, b=b)}</w:p></w:tc>')
    x = CAPT('Table', n, title) + E_ + (f'<w:tbl><w:tblPr><w:tblW w:w="{total}" w:type="dxa"/><w:jc w:val="center"/><w:tblBorders><w:top w:val="single" w:sz="4" w:space="0" w:color="auto"/><w:bottom w:val="single" w:sz="4" w:space="0" w:color="auto"/></w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="40" w:type="dxa"/><w:right w:w="40" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'
        + ''.join(f'<w:gridCol w:w="{w}"/>' for w in W) + '</w:tblGrid>')
    x += '<w:tr><w:trPr><w:tblHeader/></w:trPr>' + ''.join(cell(h, w, True, bot=True) for h, w in zip(head, W)) + '</w:tr>'
    for r in rows: x += '<w:tr><w:trPr><w:cantSplit/></w:trPr>' + ''.join(cell(c, w) for c, w in zip(r, W)) + '</w:tr>'
    x += '</w:tbl>'
    if note: x += f'<w:p><w:pPr><w:jc w:val="both"/></w:pPr>{runs(note, sz=16)}</w:p>'
    return x + E_
IMG = []
def png_size(p):
    d = open(p, 'rb').read(24); return struct.unpack('>II', d[16:24])
def FIG(n, path, caption, width_cm=8.4):
    IMG.append(path); rid = f'rId{900 + len(IMG)}'; w, h = png_size(path); cx = int(width_cm * 360000); cy = int(cx * h / w); k = len(IMG)
    pic = (f'<w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{800 + k}" name="Figure {k}"/>'
           '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
           f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="{800 + k}" name="fig{k}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
           f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing>')
    return E_ + f'<w:p><w:pPr><w:keepNext/><w:jc w:val="center"/></w:pPr><w:r>{pic}</w:r></w:p>' + f'<w:p><w:pPr><w:jc w:val="center"/></w:pPr>{runs(f"Figure {n}. ", b=True)}{runs(caption)}</w:p>' + E_
def REFP(t): return f'<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="8"/></w:numPr><w:ind w:left="425" w:hanging="425"/><w:jc w:val="both"/></w:pPr>{runs(t)}</w:p>'
def NOMEN(rows):
    x = '<w:tbl><w:tblPr><w:tblW w:w="4950" w:type="dxa"/><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid><w:gridCol w:w="1100"/><w:gridCol w:w="3850"/></w:tblGrid>'
    for a, b in rows:
        if b is None: x += f'<w:tr><w:tc><w:tcPr><w:tcW w:w="4950" w:type="dxa"/><w:gridSpan w:val="2"/></w:tcPr><w:p>{runs(a, b=True, i=True)}</w:p></w:tc></w:tr>'; continue
        x += f'<w:tr><w:tc><w:tcPr><w:tcW w:w="1100" w:type="dxa"/></w:tcPr><w:p><w:pPr><w:ind w:left="34"/></w:pPr>{runs(a)}</w:p></w:tc><w:tc><w:tcPr><w:tcW w:w="3850" w:type="dxa"/></w:tcPr><w:p><w:pPr><w:ind w:left="34"/></w:pPr>{runs(b)}</w:p></w:tc></w:tr>'
    return x + '</w:tbl>'
def setpara(p, text_runs):
    """keep a template paragraph's properties, replace its runs"""
    m = re.match(r'(<w:p[ >].*?</w:pPr>)', p, re.S); return (m.group(1) if m else re.match(r'<w:p[^>]*>', p).group()) + text_runs + '</w:p>'
def front(title, authors_runs, affs, email, abstract, keywords):
    t = ELS[2]; ps = re.findall(r'<w:p[ >].*?</w:p>', t, re.S); rep = {}
    rep[0] = setpara(ps[0], f'<w:r><w:rPr>{F}<w:b/><w:sz w:val="32"/><w:szCs w:val="32"/></w:rPr><w:t xml:space="preserve">{esc(title)}</w:t></w:r>')
    rep[3] = setpara(ps[3], authors_runs)
    for k, i in enumerate((6, 7, 8)):
        rep[i] = setpara(ps[i], runs(affs[k], sz=16)) if k < len(affs) else ''
    rep[10] = setpara(ps[10], runs('Corresponding Author Email: ', sz=16) + runs(email, sz=16))
    rep[26] = setpara(ps[26], runs(abstract))
    rep[29] = setpara(ps[29], runs(keywords)); rep[30] = ''
    out = t
    for i in sorted(rep, reverse=True):
        a = out.index(ps[i]); out = out[:a] + rep[i] + out[a + len(ps[i]):]
    return out
def build(out, front_xml, body, back_single=None):
    d = '/tmp/ijsse_build'; shutil.rmtree(d, ignore_errors=True); zipfile.ZipFile(TPL).extractall(d)
    doc = open(f'{d}/word/document.xml').read(); head = doc[:doc.index('<w:body>') + 8]; tail = doc[doc.rindex('</w:body>'):]
    xml = head + ELS[0] + ELS[1] + front_xml + ''.join(ELS[3:6]) + ''.join(body) + ELS[155] + (back_single or '') + ELS[156] + ELS[157] + tail
    if 'xmlns:m=' not in xml[:3000]: xml = xml.replace('<w:document ', '<w:document xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" ', 1)
    open(f'{d}/word/document.xml', 'w').write(xml)
    rels = open(f'{d}/word/_rels/document.xml.rels').read()
    for k, p in enumerate(IMG, 1):
        shutil.copy(p, f'{d}/word/media/pd_fig{k}.png')
        rels = rels.replace('</Relationships>', f'<Relationship Id="rId{900 + k}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/pd_fig{k}.png"/></Relationships>')
    open(f'{d}/word/_rels/document.xml.rels', 'w').write(rels)
    if os.path.exists(out): os.remove(out)
    z = zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED)
    for root, _, fs in os.walk(d):
        for f in fs: p = os.path.join(root, f); z.write(p, os.path.relpath(p, d))
    z.close()
