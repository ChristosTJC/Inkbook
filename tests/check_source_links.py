"""Read notes across editions, ports, the offline snapshot and an exported PDF."""
import sys
import tempfile
import zipfile
import os
from pathlib import Path
from unittest.mock import patch

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'examples'))
from acceptance import Vault, browser_check
from inkbook.api import dispatch
from inkbook.deepseek import for_model
from inkbook.exporter import export_bytes
from inkbook.preview import write_note_preview
from inkbook.textbook_tools import TextbookSession
from inkbook.textbooks import install, lookup, served_file


def make_epub(path):
    body=''.join(f'<p>Problem {n}. Distinguish differentiability from analyticity in a neighborhood.</p>'
                 for n in range(100))+'<p>LastSourceMarker</p>'
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('mimetype','application/epub+zip')
        z.writestr('META-INF/container.xml','<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr('book.opf','<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="book"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Complex</dc:title><dc:identifier id="book">complex</dc:identifier><dc:language>en</dc:language></metadata><manifest><item id="s" href="body.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="s"/></spine></package>')
        z.writestr('body.xhtml','<html xmlns="http://www.w3.org/1999/xhtml"><body>'+body+'</body></html>')


def check(directory):
    v=Vault(directory/'v',8898)
    with pymupdf.open() as doc:
        for n in range(3):
            doc.new_page().insert_text((40,90),f'Complex analysis. Page {n+1}.')
        doc.save(directory/'course.pdf')
    make_epub(directory/'course.epub')
    pdf=install(v,'复变',directory/'course.pdf',title='复变讲义',grade='大二')['book']
    epub=install(v,'复变',directory/'course.epub',title='配套例题',grade='大三')['book']
    session=TextbookSession(v)
    def cite(book,page,text):
        return session.cited_blocks('复变',book['grade'],[{'key':'current'+book['format'],'text':text,
            'textbook_ref':{'book_id':book['book_id'],'page':page}}])[0]
    last=epub['pages']
    assert last>1
    current=cite(pdf,3,'在一点解析，要求函数在该点的某个邻域处处可导。')
    current_epub=cite(epub,last,'对照例题。')
    assert '127.0.0.1' not in current['text']+current_epub['text']
    pdf_route=f"/textbooks/{pdf['book_id']}/book.pdf#page=3"
    epub_route=f"/textbooks/{epub['book_id']}/book.epub"
    epub_page=f"/textbooks/{epub['book_id']}/page-{last}.pdf"
    old_host='http://localhost:8123'
    external='https://example.org'+pdf_route
    old_pdf=f'[教材依据 · 书页 3]({old_host}{pdf_route})'
    old_epub=f'[教材依据 · 《配套例题》，EPUB 排版位置 {last}]({old_host}{epub_route})'
    source_figure=v.asset(b'<svg viewBox="0 0 100 40"><line x1="5" y1="10" x2="90" y2="10" stroke="blue"/></svg>')
    receipt=v.create('复变','解析函数','点与邻域',[current,{'key':'external','text':f'[课程网站]({external})'},
        {'key':'diagram','kind':'image','asset':source_figure,'caption':'邻域示意 '+old_pdf,'width':30},
        {'key':'older','text':old_epub},current_epub])
    note=v.read(receipt['note_id'])
    snapshot=write_note_preview(v,note['id'])
    raw_pdf=Path(pdf['original_path']).as_uri()+'#page=3'
    raw_epub=Path(epub['original_path']).as_uri()
    one_page=served_file(v,epub['book_id'],f'page-{last}.pdf')
    with pymupdf.open(one_page) as doc:
        assert len(doc)==1 and 'LastSourceMarker' in doc[0].get_text()
    with patch.dict(os.environ,{'INKBOOK_PREVIEW':'file'}):
        page=dispatch(v,'lookup_textbook',{'course':'复变','grade':'大二','page':3},local=True)['results'][0]
        assert page['url']==page['file_url']==raw_pdf and page['editor_url'].endswith(pdf_route)
        assert 'file_url' not in for_model(page) and 'editor_url' not in for_model(page)
    again=lookup(v,'复变',grade='大三',book_id=epub['book_id'],page=last)
    assert again['results'][0]['url'].endswith(epub_page)
    results=browser_check(v,note['id'],note['blocks'][0]['id'],directory,mode='sourceLinks',
        targets=[pdf_route,external,pdf_route,epub_page,epub_page,epub_route],snapshot=snapshot.as_uri(),
        epubPage=epub_page,offlineTargets=[raw_pdf,external,raw_pdf,one_page.as_uri(),one_page.as_uri(),raw_epub])
    with pymupdf.open(stream=export_bytes(v,{'note_id':note['id'],'format':'pdf'}),filetype='pdf') as out:
        urls={link.get('uri') for page in out for link in page.get_links()}
        assert 'http://127.0.0.1:8898'+pdf_route in urls
        assert 'http://127.0.0.1:8898'+epub_page in urls
        assert external in urls and not any(u and u.startswith('file:') for u in urls)
        results['exported_pages']=len(out)
    assert v.read(note['id'])['version']==note['version']
    print(results)


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='is-') as tmp:
        check(Path(tmp))
