"""Bibliographic discovery and streaming of publicly offered textbook files."""
import ipaddress
import json
import re
import socket
import unicodedata
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


MAX_BOOK = 512 * 1024 * 1024
USER_AGENT = "Inkbook/1.0 (+https://github.com/ChristosTJC/Inkbook)"
KNOWN = [{
    "title":"Think Python", "author":"Allen B. Downey", "edition":"2", "isbn":["9781491939369"],
    "source_url":"https://greenteapress.com/wp/think-python-2e/",
    "download_url":"https://greenteapress.com/thinkpython2/thinkpython2.pdf",
    "access":"作者公开下载", "aliases":["Think Python 2e","Think Python 2nd Edition"],
}]


def plain(value):
    return re.sub(r"[\W_]+","",unicodedata.normalize("NFKC",str(value)).casefold())


def edition_key(value):
    text = unicodedata.normalize("NFKC",str(value)).lower().strip()
    ordinals = ('first','second','third','fourth','fifth','sixth','seventh','eighth','ninth','tenth')
    if text.removesuffix(' edition') in ordinals:
        return str(ordinals.index(text.removesuffix(' edition'))+1)
    for i, cn in reversed(list(enumerate("一二三四五六七八九十",1))):
        text = text.replace("第"+cn+"版","第"+str(i)+"版")
    n = re.fullmatch(r"(?:第\s*)?(\d+)(?:\s*(?:版|e|nd|st|rd|th)(?:\s*edition)?)?",text)
    return n[1] if n else plain(text)


def stated_editions(text):
    pattern = (r'第\s*(?:\d+|[一二三四五六七八九十]+)\s*版|'
               r'\b(?:(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+edition|'
               r'\d+(?:st|nd|rd|th)\s+edition|\d{1,2}e)\b')
    return {edition_key(re.sub(r'\s+',' ',s)) for s in re.findall(pattern,unicodedata.normalize('NFKC',text),re.I)}


def matches(book, title="", edition="", author="", isbn=""):
    if isbn:
        isbns = {plain(v) for v in book.get("isbn",[])}
        if isbns and plain(isbn) not in isbns:
            return False
        if plain(isbn) in isbns:
            return not (edition and book.get('edition') and edition_key(edition)!=edition_key(book['edition']))
    names = [book["title"], *book.get("aliases",[])]
    if not title or plain(title) not in {plain(v) for v in names}:
        return False
    if isbn and not book.get("isbn"):
        return False
    return (not edition or edition_key(edition)==edition_key(book.get("edition",""))) and (
        not author or plain(author) in plain(book.get("author","")))


def public_url(url):
    p = urlsplit(url)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.port not in (None,443):
        raise ValueError("教材地址须为公开的 HTTPS 网址")
    addresses = socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError("教材网址须指向公网服务器")
    return url


class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req,fp,code,msg,headers,public_url(urljoin(req.full_url,newurl)))


def open_public(url, timeout=15):
    req = Request(public_url(url),headers={"User-Agent":USER_AGENT})
    return build_opener(PublicRedirect()).open(req,timeout=timeout)


def search_catalog(query):
    params = urlencode({"query.bibliographic":query,"filter":"type:book","rows":8})
    with open_public("https://api.crossref.org/works?"+params,timeout=6) as response:
        rows = json.loads(response.read(2_000_000))["message"]["items"]
    results = []
    for r in rows:
        if not r.get("title"):
            continue
        license_urls = [x.get("URL","") for x in r.get("license",[])]
        opened = any(urlsplit(u).hostname in {"creativecommons.org","www.creativecommons.org"}
                     and urlsplit(u).path.startswith(("/licenses/","/publicdomain/")) for u in license_urls)
        files = [l["URL"] for l in r.get("link",[]) if l.get("content-type") in ("application/pdf","application/epub+zip")
                 and l.get("URL","").startswith("https://")]
        results.append({"title":r["title"][0],"author":"、".join(" ".join(p for p in
                        (a.get("given"),a.get("family") or a.get("name")) if p) for a in r.get("author",[])[:6]),
                        "edition":str(r.get("edition-number","")), "isbn":r.get("ISBN",[]),
                        "source_url":r.get("URL",""),"download_url":files[0] if files and opened else "",
                        "access":"出版社登记的开放全文" if files and opened else "书目线索，需核对全文入口"})
    return results


class BookLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.active = None
        self.base = None

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag=="base" and not self.base:
            self.base = data.get("href")
        if tag=="a" and data.get("href"):
            self.active = [data["href"],data.get("title") or ""]
            self.links.append(self.active)
        if tag=="meta" and data.get("name","").lower()=="citation_pdf_url" and data.get("content"):
            self.links.append([data["content"],"PDF"])

    def handle_data(self, data):
        if self.active is not None:
            self.active[1] += data

    def handle_endtag(self, tag):
        if tag=="a":
            self.active = None


def preview_link(url, label=""):
    value = (urlsplit(url).path + " " + label).lower()
    return bool(re.search(r"样章|试读|习题答案|电子教案|课件|目录下载|sample|preview|excerpt|solutions.manual",value))


def official_file(source_url, download_url=""):
    """Verify the full file really is offered on the supplied publisher/author page."""
    with open_public(source_url) as response:
        landed = response.geturl()
        header = response.read(1024)
        if b"%PDF-" in header or header.startswith(b"PK\x03\x04"):
            if (download_url and download_url not in (landed,source_url)) or preview_link(landed):
                raise ValueError("来源与指定教材文件不符")
            return landed
        html = header + response.read(2_500_000)
        parser = BookLinks()
        parser.feed(html.decode(response.headers.get_content_charset() or "utf-8","replace"))
    base = urljoin(landed, parser.base or "")
    links = []
    for href,label in parser.links:
        url = urljoin(base,href).split("#")[0]
        if not url.startswith("https://") or preview_link(url,label):
            continue
        if download_url and url == download_url:
            return url
        if re.search(r"\.(pdf|epub)$",urlsplit(url).path,re.I) or re.search(r"\b(PDF|EPUB)\b",label,re.I):
            links.append(url)
    links = list(dict.fromkeys(links))
    if not download_url and len(links)==1:
        return links[0]
    if links and not download_url:
        raise ValueError("来源页提供多个文件，请按书名和版次选择原书链接："+"、".join(links[:6]))
    raise ValueError("来源页没有提供所选的完整 PDF 或 EPUB。可以保留在线阅读入口或导入自己的原书。")


def download(url,target):
    if preview_link(url):
        raise ValueError("所选文件是试读或配套资料")
    with open_public(url,timeout=35) as response, target.open("wb") as output:
        length = response.headers.get("Content-Length")
        if length and int(length)>MAX_BOOK:
            raise ValueError("单册教材超过 512 MiB")
        size = 0
        while chunk := response.read(1024*1024):
            size += len(chunk)
            if size>MAX_BOOK:
                raise ValueError("单册教材超过 512 MiB")
            output.write(chunk)
        if length and size!=int(length):
            raise ValueError("下载中断，请重新获取教材")
