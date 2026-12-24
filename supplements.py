"""Screen NLM PMC OA supplementary files linked to a fixed trial/article list.

Python 3.10+, lxml, pypdfium2. Run 'python supplements.py --help'.
Source: NIH NLM NCBI PubMed Central Article Datasets on AWS
https://registry.opendata.aws/ncbi-pmc/ (access dates in supplement_index.csv).
Keep supplement_cache/ and supplement_mentions.csv local. Only supplement_index.csv
and supplement_hits.csv are context-free. No clinical classification is implied.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import threading
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from zipfile import ZipFile

from lxml import etree as ET
import pypdfium2 as pdf

BASE = Path(__file__).resolve().parent
PMC = "https://pmc-oa-opendata.s3.amazonaws.com/"
FORMATS = {".pdf", ".docx", ".xlsx"}
MB = 1024 * 1024
PDF_LOCK = threading.Lock()  # PDFium must not be called concurrently.
IDENTITY = "nct pmid pmcid".split()
SOURCE = "version file member source_url".split()
INDEX = IDENTITY + SOURCE + (
    "status metadata_url license_code accessed_utc sha256 bytes xml_link "
    "units nonempty_units text_chars hits"
).split()
HITS = IDENTITY + SOURCE + "locator occurrence term family scope".split()


class Skip(Exception):
    """Reason code carried through to the file-level audit."""


def status(exc):
    if isinstance(exc, Skip):
        return str(exc)
    if isinstance(exc, HTTPError):
        return f"http_{exc.code}"
    return type(exc).__name__


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise Skip("redirect_blocked")


def get(url, cache, limit, offline, md5=""):
    """Read only anonymous public NLM S3 objects, never follow redirects."""
    if not url.startswith(PMC):
        raise Skip("host_blocked")
    if cache.exists() and cache.stat().st_size <= limit:
        buf = cache.read_bytes()
        if not md5 or hashlib.md5(buf, usedforsecurity=False).hexdigest() == md5:
            return buf
    if offline:
        raise Skip("not_cached")
    for attempt in range(3):
        try:
            req = Request(url, headers={"User-Agent": "ICI reporting audit/1.0"})
            with build_opener(NoRedirect()).open(req, timeout=30) as response:
                n = int(response.headers.get("Content-Length", 0))
                if n > limit:
                    raise Skip("size_limit")
                buf = response.read(limit + 1)
            if len(buf) > limit:
                raise Skip("size_limit")
            if n and len(buf) != n:
                raise OSError("short read")
            if md5 and hashlib.md5(buf, usedforsecurity=False).hexdigest() != md5:
                raise Skip("checksum_mismatch")
            cache.parent.mkdir(exist_ok=True, parents=True)
            temp = cache.with_suffix(".partial")
            temp.write_bytes(buf)
            temp.replace(cache)
            return buf
        except HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, OSError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def xml(data):
    return ET.fromstring(data, parser=ET.XMLParser(no_network=True, resolve_entities=False,
                                                   load_dtd=False, huge_tree=False))


def article(path, pmc):
    """Use the locally screened XML version and compare file references."""
    if not path.exists():
        return "1", None
    root = xml(path.read_bytes())
    version = root.findtext('front/article-meta/article-id[@pub-id-type="pmcid-ver"]')
    if version and not re.fullmatch(pmc + r"\.\d+", version):
        raise Skip("version_mismatch")
    names = set()
    for el in root.iter("media", "supplementary-material", "inline-supplementary-material"):
        ref = el.get("{http://www.w3.org/1999/xlink}href")
        if ref and not urlsplit(ref).netloc:
            names.add(unquote(PurePosixPath(urlsplit(ref).path).name))
    return (version or "PMC.1").split(".")[1], names


def members(archive):
    """Bound expansion. Read by member only, never unpack files to disk."""
    entries = [e for e in archive.infolist() if not e.is_dir()]
    if len(entries) > 4000 or sum(e.file_size for e in entries) > 140 * MB:
        raise Skip("archive_limit")
    if any(e.flag_bits & 1 for e in entries):
        raise Skip("encrypted")
    if any(e.file_size > 40 * MB for e in entries):
        raise Skip("member_limit")
    if len(set(e.filename for e in entries)) != len(entries):
        raise Skip("duplicate_member")
    return entries


def pdf_units(data):
    if not data.startswith(b"%PDF-"):
        raise Skip("invalid_pdf")
    with PDF_LOCK, pdf.PdfDocument(data) as doc:
        if len(doc) > 2000:
            raise Skip("page_limit")
        for i in range(len(doc)):
            page = doc[i]
            try:
                tp = page.get_textpage()
                try:
                    value = tp.get_text_bounded()
                finally:
                    tp.close()
            finally:
                page.close()
            yield f"p. {i+1}", value


def docx_units(z):
    root = xml(z.read("word/document.xml"))
    tag = lambda item: "{*}" + item
    rows = {r: f"table {i} row {j}" for i, t in enumerate(root.iter(tag("tbl")), 1)
            for j, r in enumerate(t.findall(tag("tr")), 1)}
    for i, p in enumerate(root.iter(tag("p")), 1):
        if next(p.iterancestors(tag("tr")), None) in rows:
            continue
        yield f"paragraph {i}", "".join(x.text or "" for x in p.iter(tag("t")))
    for row, label in rows.items():
        yield label, " | ".join(" ".join("".join(x.text or "" for x in p.iter(tag("t")))
                                         for p in c.iter(tag("p"))) for c in row.findall(tag("tc")))


def xlsx_units(z):
    """Read XML cell values and cached formula results only. Ignore links."""
    def content(node):
        return "".join(t.text or "" for t in node.iter("{*}t"))

    strings = []
    if "xl/sharedStrings.xml" in z.namelist():
        strings = [content(si) for si in xml(z.read("xl/sharedStrings.xml")).iter("{*}si")]
    rels = {r.get("Id"): r.get("Target") for r in xml(z.read("xl/_rels/workbook.xml.rels"))
            if r.get("TargetMode") != "External" and r.get("Type", "").endswith("/worksheet")}
    sheets = xml(z.read("xl/workbook.xml")).iter("{*}sheet")
    for i, sheet in enumerate(sheets, 1):
        rid = next((v for k, v in sheet.items() if k.endswith("}id")), "")
        if rid not in rels:
            continue
        name = posixpath.normpath(posixpath.join("xl", rels[rid])).lstrip("/")
        if not re.fullmatch(r"xl/worksheets/[^/]+\.xml", name):
            raise Skip("bad_sheet_path")
        for j, row in enumerate(xml(z.read(name)).iter("{*}row"), 1):
            cells = []
            for cell in row.findall("{*}c"):
                value = cell.findtext("{*}v") or ""
                if cell.get("t") == "s" and value:
                    value = strings[int(value)]
                elif cell.get("t") == "inlineStr":
                    value = content(cell)
                cells.append(value)
            yield f"sheet {i} row {int(row.get('r', j))}", " | ".join(cells)


def units(data, kind):
    if kind == ".pdf":
        yield from pdf_units(data)
        return
    with ZipFile(io.BytesIO(data)) as z:
        entries = members(z)
        if any("vbaproject" in e.filename.lower() for e in entries):
            raise Skip("macro_container")
        yield from (docx_units(z) if kind == ".docx" else xlsx_units(z))


def fold(text):
    value = unicodedata.normalize("NFKD", text).lower().replace("’", "'")
    value = "".join(c for c in value if not unicodedata.combining(c))
    return " ".join(re.sub(r"[‐‑‒–—−-]", " ", value).split())


def make_matcher(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        terms = {fold(row["term"]): row for row in csv.DictReader(f)}
    # Include common plurals and stand-alone Sjögren as screening aliases.
    for plural, key in (("arthralgias", "arthralgia"), ("myalgias", "myalgia"),
                        ("joint pains", "joint pain"), ("dry eyes", "dry eye"),
                        ("sjogren", "sjogren syndrome"), ("sjogren's", "sjogren's syndrome"),
                        ("sjogrens syndrome", "sjogren's syndrome")):
        if key in terms:
            terms.setdefault(plural, terms[key])
    regex = re.compile(r"(?<![a-z])(?:" + "|".join(map(re.escape, sorted(terms, key=len, reverse=True))) +
                       r")(?![a-z])")
    return regex, terms


def screen(record, data, kind, matcher):
    regex, terms = matcher
    hits = []
    n = m = chars = 0
    try:
        for label, text in units(data, kind):
            n += 1
            text = fold(re.sub(r"(?i)(?<=[a-z])[-‐]\s*\n\s*(?=[a-z])", "", text))
            m += bool(text)
            chars += len(text)
            if chars > 16 * MB or n > 500000 or len(hits) > 50000:
                raise Skip("text_limit")
            for i, match in enumerate(regex.finditer(text), 1):
                context = text[max(0, match.start()-115):match.end()+145]
                hits.append(dict(**{k: record.get(k, "") for k in SOURCE},
                                 locator=label, occurrence=i, context=context,
                                 **terms[match.group()]))
        state = "screened" if m else "no_extractable_text"
    except Exception as exc:
        state = ("partial_" if m else "extract_") + status(exc)
    return [(dict(record, status=state, units=n, nonempty_units=m, text_chars=chars, hits=len(hits)), hits)]


def read_file(row, name, checksum, cache, options, matcher):
    kind = PurePosixPath(name).suffix.lower()
    row = dict(row, file=name, source_url=PMC + row["version"] + "/" + quote(name, safe=""))
    if kind not in FORMATS | {".zip"}:
        return [(dict(row, status="unsupported_format"), [])]
    try:
        path = cache / (hashlib.sha256(name.encode()).hexdigest() + ".bin")
        # A workbook may contain large embedded images, which are never read.
        # The separate archive expansion, entry-size and text limits still apply.
        cap = {".xlsx": 140, ".pdf": 64}.get(kind, 40)
        data = get(row["source_url"], path, cap * MB, options.offline, checksum)
        row.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                   accessed_utc=datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date().isoformat())
        if kind != ".zip":
            return screen(row, data, kind, matcher)
        out = []
        with ZipFile(io.BytesIO(data)) as z:
            for entry in members(z):
                ext = PurePosixPath(entry.filename).suffix.lower()
                detail = dict(row, member=entry.filename)
                if ext not in FORMATS or entry.filename.startswith("__MACOSX/"):
                    out.append((dict(detail, status="unsupported_member"), []))
                    continue
                try:
                    out.extend(screen(detail, z.read(entry), ext, matcher))
                except Exception as exc:
                    out.append((dict(detail, status="member_" + status(exc)), []))
        return out or [(dict(row, status="empty_archive"), [])]
    except Exception as exc:
        return [(dict(row, status="file_" + status(exc)), [])]


def process(pair, options, matcher):
    pmid, pmc = pair
    info = {}
    try:
        v, refs = article(options.root / "xml" / f"{pmc}.xml", pmc)
        version = pmc + "." + v
        cache = options.root / "supplement_cache" / version
        url = PMC + version + "/" + version + ".json"
        info.update(version=version, metadata_url=url)
        meta = json.loads(get(url, cache / "metadata.json", 2 * MB, options.offline))
        if meta.get("pmcid") != pmc or str(meta.get("version")) != v or str(meta.get("pmid")) != pmid:
            raise Skip("id_mismatch")
        info["license_code"] = meta.get("license_code")
        if meta.get("is_pmc_openaccess") is not True:
            raise Skip("not_pmc_oa")
        if meta.get("is_retracted") is not False:
            raise Skip("retraction_check_failed")
        files = {}
        for uri in meta.get("media_urls") or []:
            item = urlsplit(uri)
            name = unquote(item.path.rsplit("/", 1)[-1])
            if (item.scheme != "s3" or item.netloc != "pmc-oa-opendata" or
                    item.path.rsplit("/", 1)[0] != "/" + version or
                    not name or re.search(r"[/\\\x00-\x1f]", name) or name in (".", "..")):
                continue
            checksum = parse_qs(item.query).get("md5", [""])[0]
            if (refs and name in refs) or PurePosixPath(name).suffix.lower() in FORMATS | {".zip"}:
                files[name] = checksum
        out = []
        for name, checksum in sorted(files.items()):
            flag = "unknown" if refs is None else ("Y" if name in refs else "N")
            out.extend(read_file(dict(info, xml_link=flag), name, checksum, cache, options, matcher))
        for name in sorted((refs or set()) - files.keys()):
            out.append((dict(info, file=name, xml_link="Y", status="not_in_oa_media"), []))
        return out or [(dict(info, status="no_candidate_media"), [])]
    except Exception as exc:
        return [(dict(info, status="metadata_" + status(exc)), [])]


def safe(text):
    # Disable spreadsheet formula interpretation of untrusted file names or snippets.
    if isinstance(text, str) and text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def export(folder, name, fields, rows):
    path = folder / (name + ".csv")
    tmp = path.with_suffix(".partial")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: safe(row.get(k, "")) for k in fields})
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=BASE, help="Root for terms.csv, xml/ and cache")
    parser.add_argument("--targets", type=Path, help="Defaults to article_targets.csv in root")
    parser.add_argument("--out", type=Path, help="Defaults to root")
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=2)
    parser.add_argument("--offline", action="store_true", help="Only use local files")
    parser.add_argument("--pmcid", nargs="+", help="Optional subset for testing")
    options = parser.parse_args()
    out = options.out or options.root
    out.mkdir(parents=True, exist_ok=True)
    matcher = make_matcher(options.root / "terms.csv")
    table = defaultdict(set)
    index, mentions = [], []
    with (options.targets or options.root / "article_targets.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in sorted(csv.DictReader(f), key=lambda r: r.get("n_ids") != "1"):
            src = {k: row[k].strip() for k in IDENTITY}
            if options.pmcid and src["pmcid"] not in options.pmcid:
                continue
            if row["oa"].strip().upper() != "Y" and row.get("author_manuscript", "") != "Y":
                index.append(dict(src, status="not_oa_target"))
            elif not re.fullmatch("PMC[0-9]+", src["pmcid"]) or not src["pmid"].isdigit():
                index.append(dict(src, status="missing_or_invalid_id"))
            else:
                table[src["pmid"], src["pmcid"]].add(src["nct"])
    if len({pmc for pmid, pmc in table}) != len(table):
        raise ValueError("Conflicting PMIDs for a PMCID in the target list.")
    print(f"{len(table)} distinct publication targets, {len(index)} skipped links", flush=True)
    with ThreadPoolExecutor(max_workers=options.workers) as pool:
        tasks = pool.map(lambda pair: process(pair, options, matcher), table)
        for i, ((pmid, pmc), files) in enumerate(zip(table, tasks), 1):
            for nct in sorted(table[pmid, pmc]):
                for record, hits in files:
                    index.append(dict(record, nct=nct, pmid=pmid, pmcid=pmc))
                    mentions.extend(dict(hit, nct=nct, pmid=pmid, pmcid=pmc) for hit in hits)
            if i % 25 == 0:
                print(i, Counter(row["status"] for row in index), flush=True)
    export(out, "supplement_index", INDEX, index)
    export(out, "supplement_hits", HITS, mentions)
    export(out, "supplement_mentions", HITS + ["context"], mentions)
    print(Counter(row["status"] for row in index), len(mentions), "linked term hits", flush=True)


if __name__ == "__main__":
    main()
