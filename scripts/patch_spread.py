#!/usr/bin/env python3
"""Pair genuine pdf2zh v1 alternating output; optionally apply reviewed text patches."""
import argparse
import json
from pathlib import Path
import re
import tempfile
import unicodedata
from collections import defaultdict
import fitz

def normalize(text):
    return ''.join(unicodedata.normalize('NFKC',text).split())

def render(page, clip=None, zoom=1):
    return page.get_pixmap(matrix=fitz.Matrix(zoom,zoom),clip=clip,alpha=False)

def same_pixels(first, second):
    return (first.width,first.height,first.samples)==(second.width,second.height,second.samples)

def layout(value, font, size, width):
    for para in value.split('\n'):
        if not para:
            yield ''
            continue
        row=''
        tokens=re.findall(r'[A-Za-z0-9][A-Za-z0-9./_+%°²³−-]*|.',para)
        for token in tokens:
            if not row and token.isspace():
                continue
            if font.text_length(row+token,fontsize=size)>width:
                if not row or font.text_length(token,fontsize=size)>width:
                    raise ValueError(f'token exceeds available width: {token[:32]}')
                if token in '，。、；：？！）》】' and len(row)>1:
                    yield row[:-1].rstrip()
                    row=row[-1]+token
                else:
                    yield row.rstrip()
                    row=token.lstrip()
            else:
                row += token
        if row:
            yield row.rstrip()

def copy_uris(to, src, x=0, exclude=()):
    for item in src.get_links():
        if item['kind']==fitz.LINK_URI and not any(item['from'].intersects(r) for r in exclude):
            to.insert_link(dict(kind=fitz.LINK_URI,uri=item['uri'],**{'from':item['from']+(x,0,x,0)}))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path)
    cli.add_argument('dual',type=Path,help='Official pdf2zh v1 EN/ZH interleaved PDF')
    cli.add_argument('output',type=Path)
    cli.add_argument('--patches',type=Path)
    cli.add_argument('--font',type=Path)
    args=cli.parse_args()
    if args.output.exists() or args.output.resolve() in (args.source.resolve(),args.dual.resolve()):
        cli.error('choose a fresh output path')
    if bool(args.patches)!=bool(args.font):
        cli.error('provide both --patches and --font, or neither')
    src=fitz.open(args.source)
    raw=fitz.open(args.dual)
    if raw.page_count!=src.page_count*2:
        cli.error('dual page count is not twice the original; confirm raw page order')
    corrections=defaultdict(list)
    font=fitz.Font(fontfile=str(args.font)) if args.font else None
    if args.patches:
        data=json.loads(args.patches.read_text(encoding='utf-8'))
        if not isinstance(data,list):
            cli.error('patch manifest must be an array')
        for t in data:
            n, r, value, size=t['page'],fitz.Rect(t['rect']),t['text'],float(t.get('size',10))
            if type(n) is not int or not 1<=n<=len(src) or r.is_empty or not raw[n*2-1].rect.contains(r) or not 5.5<=size<=36 or not isinstance(value,str):
                cli.error(f'bad patch page, size or box: {n} {r}')
            if any(r.intersects(v[0]) for v in corrections[n]):
                cli.error(f'overlapping patches on page {n}')
            absent=[c for c in set(value) if not c.isspace() and not font.has_glyph(ord(c))]
            if absent:
                cli.error(f'page {n} font does not cover: ' + ''.join(sorted(absent)))
            rows=list(layout(value,font,size,r.width-3))
            if rows and (1.27+1.36*(len(rows)-1))*size>=r.height:
                cli.error(f'page {n} replacement will not fit; adjust box, line breaks, or font size')
            corrections[n].append((r,rows,size))

    rr=fitz.open()
    for i, en in enumerate(src):
        a,b=raw[2*i],raw[2*i+1]
        if en.rect!=a.rect or normalize(en.get_text())!=normalize(a.get_text()) or not same_pixels(render(en), render(a)):
            cli.error(f'English original does not match alternating dual output at page {i+1}')
        rr.insert_pdf(raw,from_page=2*i+1,to_page=2*i+1)
    for i, p in enumerate(rr,1):
        if i not in corrections:
            continue
        entries=corrections[i]
        for r,_,_ in entries:
            p.add_redact_annot(r,fill=False,cross_out=False)
        p.apply_redactions(images=0,graphics=0,text=0)
        p.insert_font(fontname='RevisionCJK',fontfile=str(args.font))
        for r,rows,size in entries:
            y=r.y0+size
            for row in rows:
                if row:
                    p.insert_text((r.x0+1.3,y),row,fontsize=size,fontname='RevisionCJK')
                y+=1.36*size
        # A patch must not make collateral changes beyond the reserved box.
        # Mask the authorized rectangles independently in both renders.
        before=render(raw[2*i-1]); after=render(p)
        q=fitz.IRect(0,0,before.width,before.height)
        for r,_,_ in entries:
            m=(r+(-2,-2,2,2)).irect & q
            before.set_rect(m,(255,255,255))
            after.set_rect(m,(255,255,255))
        if not same_pixels(before,after):
            cli.error(f'collateral change outside patch on page {i}; inspect text layer and paths')
    if corrections:
        rr.subset_fonts()

    out=fitz.open()
    # Round up on a quarter-point grid so exact crops at 1x and 2x are straightforward.
    for i, en in enumerate(src):
        right=rr[i]
        w,h=en.rect.width,en.rect.height
        pos=int(w+12.999999)
        p=out.new_page(width=pos+right.rect.width,height=max(h,right.rect.height))
        p.draw_rect(fitz.Rect(w,0,pos,p.rect.height),color=None,fill=(.94,.95,.97))
        p.show_pdf_page(en.rect,src,i)
        p.show_pdf_page(right.rect+(pos,0,pos,0),rr,i)
        copy_uris(p,en)
        copy_uris(p,raw[i*2+1],pos,[z[0] for z in corrections.get(i+1,[])])
        if not same_pixels(render(en),render(p,en.rect)):
            # Composite divider can share the last fractional column of the original canvas.
            exact=fitz.Rect(0,0,int(w),int(h))
            if not same_pixels(render(en,exact),render(p,exact)):
                cli.error(f'export changed pixels of the English original on page {i+1}')
    md=src.metadata
    out.set_metadata(dict(title=(md.get('title') or args.source.stem)+' / 左原文 · 右译文',
                          author=md.get('author') or '',
                          subject='PDFMathTranslate v1 layout; see delivery note for revision status'))
    if src.get_toc():
        out.set_toc(src.get_toc())
    if not args.output.parent.exists():
        cli.error('output parent directory must exist')
    # Save next to the requested output, and only publish after a structural check.
    with tempfile.TemporaryDirectory(dir=args.output.parent) as d:
        temp=Path(d)/'compiled.pdf'
        out.save(temp,garbage=4,deflate=True)
        with fitz.open(temp) as doc:
            if len(doc)!=len(src):
                cli.error('written PDF page count mismatch')
        temp.replace(args.output)
    print(f'{len(src)} page pair(s), {sum(map(len,corrections.values()))} text patch(es); manual visual and scientific QA still required.')

if __name__=='__main__':
    main()

