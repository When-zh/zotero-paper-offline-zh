"""Translate text in common document formats while preserving their containers."""

import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import copy
import html
import io
import re
from html.parser import HTMLParser
from pathlib import Path
from shutil import copyfileobj
from xml.dom import Node, minidom
from xml.parsers.expat import ExpatError
from zipfile import BadZipFile, ZipFile

from translate import PaperError, progress


ZIP_TYPES = {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".epub"}
TEXT_TYPES = {".txt", ".md", ".markdown", ".csv", ".tsv", ".html", ".htm", ".xhtml"}
FORMATS = ZIP_TYPES | TEXT_TYPES
OOXML = {
    "word": {"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
             "http://purl.oclc.org/ooxml/wordprocessingml/main"},
    "drawing": {"http://schemas.openxmlformats.org/drawingml/2006/main",
                "http://purl.oclc.org/ooxml/drawingml/main"},
    "sheet": {"http://schemas.openxmlformats.org/spreadsheetml/2006/main",
              "http://purl.oclc.org/ooxml/spreadsheetml/main"},
}
ODF_TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
HTML_SKIP = {"script", "style", "code", "pre", "math", "svg", "textarea", "template"}
LEXICAL = re.compile(r"[A-Za-z]{2,}")
LINK = re.compile(r"https?://[^\s<>，。；！？、（）【】]+(?<![.,;!?])|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
IDENTIFIER = re.compile(r"[A-Z]{2,8}(?:[-_][A-Z0-9]+)*|[a-zA-Z]+[_/][\w/.-]+")
STATUS = {"abstract", "summary", "methods", "results", "findings", "keywords", "appendix", "median", "mean", "true", "false", "humidity", "yes", "no", "open", "closed", "enabled", "disabled", "pass", "fail"}


def chunks_for_model(section, reverse):
    # Split on sentence boundaries first so a long paragraph does not lose a
    # subject, decimal point, or citation at a fixed-width boundary.
    limit = 450 if reverse else 850
    boundary = (r"[。！？]\s*" if reverse else
                r"(?<!\bFig)(?<!\bal)(?<!\bDr)(?<!\bEq)(?<!\b[A-Za-z])[.!?]\s+(?=[A-Z])")
    # Long passages sometimes echo the preceding sentence during model retries.
    # Keep sentence inputs independent and let Inference reuse identical requests.
    if len(section) > limit:
        start = 0
        for match in re.finditer(boundary, section):
            sentence = section[start:match.end()]
            yield from split_oversize(sentence, limit)
            start = match.end()
        section = section[start:]
    yield from split_oversize(section, limit)


def split_oversize(section, limit):
    while len(section) > limit:
        cuts = [m.end() for m in re.finditer(r"[，；、]|\s+", section[:limit])]
        cut = cuts[-1] if cuts and cuts[-1] > limit//3 else limit
        for marker in re.finditer(r"\d+(?:[,.]\d+)*|\[[0-9, –-]+\]|[A-Za-z]+", section):
            if marker.start() >= cut:
                break
            if marker.start() < cut < marker.end() and marker.start():
                cut = marker.start()
                break
        yield section[:cut]
        section = section[cut:]
    if section:
        yield section


class Translator:
    def __init__(self, run, status, reverse=False):
        self.reverse = reverse
        self.lexical = re.compile(r"[一-鿿㐀-䶿豈-﫿]") if reverse else LEXICAL
        self.run = run
        self.status = status
        self.count = self.retained = self.processed = 0
        self.cache = {}

    def __call__(self, text):
        lead = text[:len(text) - len(text.lstrip())]
        tail = text[len(text.rstrip()):]
        core = text.strip()
        if (not self.lexical.search(core) or
                (IDENTIFIER.fullmatch(core) and core.casefold() not in STATUS)):
            return text
        if core not in self.cache:
            # Keep a sentence around a URL intact. Never accept a changed URL.
            links = LINK.findall(core)
            if links and len(core) < 460 and "{{" not in core:
                keys = ["{{v%d}}" % n for n in range(len(links))]
                markers = iter(keys)
                masked = LINK.sub(lambda _: next(markers), core)
                if self.lexical.search(re.sub(r"\{\{v\d+\}\}", "", masked)):
                    result = self.run(masked, label_unit=False)
                    if (result != masked and re.findall(r"\{\{v\d+\}\}", result) == keys
                            and not LINK.search(result)):
                        for key, url in zip(keys, links):
                            result = result.replace(key, url)
                        self.cache[core] = result
                        self.count += 1
                        self.processed += 1
                        return lead + result + tail
            sections = re.split("(" + LINK.pattern + ")", core)
            parts = []
            for index, section in enumerate(sections):
                if index % 2 or not section.strip():
                    parts.append(section)
                    continue
                # Keep full sentences together where possible and bound model input.
                chunks = chunks_for_model(section, self.reverse)
                translated = []
                for chunk in chunks:
                    plain = chunk.strip()
                    model_input = re.sub(r"(\d)\s+per\s*cent\b", r"\1%", plain, flags=re.I)
                    value = self.run(model_input, label_unit=len(plain.split()) <= 3) if self.lexical.search(plain) else plain
                    if value == model_input:
                        value = plain
                    self.processed += 1
                    if value != plain:
                        self.count += 1
                        leftover = (self.lexical.search(value) if self.reverse else
                                    re.search(r"(?:\b[A-Za-z]{2,}\s+){5}[A-Za-z]{2,}", value))
                        if leftover:
                            self.retained += 1
                    elif self.reverse or len(plain.split()) >= 2:
                        self.retained += 1
                    translated.append(chunk[:len(chunk)-len(chunk.lstrip())] + value +
                                      chunk[len(chunk.rstrip()):] if plain else chunk)
                if self.reverse:
                    for i in range(1, len(translated)):
                        if (translated[i-1] and translated[i] and not translated[i-1][-1].isspace()
                                and not translated[i][0].isspace()
                                and translated[i-1][-1] in ".!?"):
                            translated[i] = " " + translated[i]
                parts.append("".join(translated))
            self.cache[core] = "".join(parts)
            done = self.processed
            if self.status and done and done % 5 == 0:
                progress(self.status, stage=f"正在翻译文档 · 已处理 {done} 个文本块")
        return lead + self.cache[core] + tail


def nodes(parent):
    return [node for node in parent.childNodes if node.nodeType == Node.ELEMENT_NODE]


def matches(node, kind, names):
    return node.namespaceURI in OOXML[kind] and node.localName in names


def replace_group(text_nodes, translate):
    if not text_nodes:
        return
    source = "".join(node.data for node in text_nodes)
    result = translate(source)
    if source == result:
        return
    # A paragraph stays a single translation unit. Keep the existing run boundaries
    # approximately proportional when its styles span more than one run.
    offset = previous = 0
    for node in text_nodes:
        offset += len(node.data)
        end = round(offset * len(result) / len(source))
        node.data = result[previous:end]
        if node.parentNode.localName == "t" and node.data != node.data.strip():
            node.parentNode.setAttributeNS("http://www.w3.org/XML/1998/namespace", "xml:space", "preserve")
        previous = end


def run_group(container, kind, translate):
    pending = []
    for run in nodes(container):
        if matches(run, kind, {"r"}):
            for child in nodes(run):
                if matches(child, kind, {"t"}):
                    pending.extend(n for n in child.childNodes if n.nodeType == Node.TEXT_NODE)
                elif not matches(child, kind, {"rPr"}):
                    replace_group(pending, translate)
                    pending.clear()
        else:
            replace_group(pending, translate)
            pending.clear()
            if kind == "word" and matches(run, kind, {"hyperlink"}):
                run_group(run, kind, translate)
    replace_group(pending, translate)


def xml_part(data, kind, translate):
    if re.search(rb"<!DOCTYPE", data.replace(b"\0", b""), flags=re.I):
        raise PaperError("此文档包含暂不支持的 XML 文档类型声明。")
    document = minidom.parseString(data)
    elements = document.getElementsByTagName("*")
    if kind in ("word", "drawing"):
        for paragraph in elements:
            if matches(paragraph, kind, {"p"}) and not any(
                matches(child, kind, {"fldChar", "instrText", "fldSimple"})
                for child in paragraph.getElementsByTagName("*")
            ):
                run_group(paragraph, kind, translate)
    elif kind == "sheet":
        for group in elements:
            if not matches(group, kind, {"si", "is"}):
                continue
            if group.localName == "is" and any(matches(child, kind, {"f"}) for child in nodes(group.parentNode)):
                continue
            texts = [
                n for element in group.getElementsByTagName("*")
                if matches(element, kind, {"t"}) and not matches(element.parentNode, kind, {"rPh"})
                for n in element.childNodes if n.nodeType == Node.TEXT_NODE
            ]
            replace_group(texts, translate)
    elif kind == "nav":
        for text in elements:
            if text.namespaceURI == "http://www.daisy.org/z3986/2005/ncx/" and text.localName == "text":
                replace_group([n for n in text.childNodes if n.nodeType == Node.TEXT_NODE], translate)
    else:
        for paragraph in elements:
            if paragraph.namespaceURI == ODF_TEXT and paragraph.localName in {"p", "h", "a", "span"}:
                for n in paragraph.childNodes:
                    if n.nodeType == Node.TEXT_NODE:
                        n.data = translate(n.data)
    return document.toxml(encoding="utf-8")


class HTMLText(HTMLParser):
    def __init__(self, source, translate):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.line_starts = [0, *(m.end() for m in re.finditer("\n", source))]
        self.translate = translate
        self.parts = []
        self.pending = []
        self.skip = []

    def flush(self):
        original = "".join(self.pending)
        text = html.unescape(original)
        value = text if self.skip else self.translate(text)
        self.parts.append(original if value == text else html.escape(value, quote=False))
        self.pending.clear()

    def handle_starttag(self, tag, attrs):
        self.flush()
        self.parts.append(self.get_starttag_text())
        if tag in HTML_SKIP:
            self.skip.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.flush()
        self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        self.flush()
        line, column = self.getpos()
        start = self.line_starts[line - 1] + column
        self.parts.append(self.source[start:self.source.index(">", start) + 1])
        if self.skip and self.skip[-1] == tag:
            self.skip.pop()

    def handle_data(self, data):
        self.pending.append(data)

    def handle_entityref(self, name):
        self.pending.append("&" + name + ";")

    def handle_charref(self, name):
        self.pending.append("&#" + name + ";")

    def handle_comment(self, data):
        self.flush()
        self.parts.append("<!--" + data + "-->")

    def handle_decl(self, decl):
        self.flush()
        self.parts.append("<!" + decl + ">")

    def handle_pi(self, data):
        self.flush()
        self.parts.append("<?" + data + ">")

    def unknown_decl(self, data):
        self.flush()
        self.parts.append("<![" + data + "]>")


def translate_html(text, translate):
    parser = HTMLText(text, translate)
    parser.feed(text)
    parser.close()
    parser.flush()
    return "".join(parser.parts)


def decode(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16"
    try:
        return data.decode("utf-8-sig"), "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    except UnicodeDecodeError:
        for encoding in ("gb18030", "cp1252"):
            try:
                return data.decode(encoding), "utf-8-sig"
            except UnicodeDecodeError:
                pass
    raise PaperError("无法识别文档的文字编码。请用 UTF-8 保存后再试。")


def markdown(text, translate):
    lines = []
    fence = front_matter = None
    for index, line in enumerate(text.splitlines(keepends=True)):
        stripped = line.strip()
        if index == 0 and stripped == "---":
            front_matter = True
            lines.append(line)
            continue
        if front_matter:
            front_matter = stripped not in {"---", "..."}
            lines.append(line)
            continue
        marker = re.match(r"^(\x60{3,}|~{3,})", stripped)
        if marker:
            delimiter = marker[0]
            if fence is None:
                fence = delimiter
            elif not stripped[len(delimiter):].strip() and delimiter.startswith(fence):
                fence = None
            lines.append(line)
            continue
        if fence or line.startswith(("    ", "\t")) or not re.search(r"[A-Za-z]{2}|[㐀-鿿豈-﫿]", line):
            lines.append(line)
            continue
        # Protect link destinations, code, inline math, tags and Markdown markers.
        tokens = re.split(r"(`+[^`]+?`+|\$[^$\n]+\$|\]\([^\n]*?\)|<[^>\n]+>|"
                          r"^\s*(?:#{1,6}|[-+*]|\d+[.)]|>)+[ \t]+|[!*_~|\[\]]|\\.)", line)
        lines.append("".join(t if i % 2 else translate(t) for i, t in enumerate(tokens)))
    return "".join(lines)


def delimited(text, extension, translate):
    try:
        dialect = csv.Sniffer().sniff(text[:16384], delimiters=",;\t") if extension == ".csv" else csv.excel_tab
    except csv.Error:
        dialect = csv.excel
    result = io.StringIO(newline="")
    writer = csv.writer(result, dialect=dialect, lineterminator="\r\n" if "\r\n" in text else "\n")
    def cell_text(cell):
        if cell.lstrip().startswith(("=", "+", "-", "@")) or re.fullmatch(r"[+-]?[\d.,%\s]+", cell):
            return cell
        value = translate(cell)
        return cell if value.lstrip().startswith(("=", "+", "-", "@")) else value

    for row in csv.reader(io.StringIO(text, newline=""), dialect=dialect):
        writer.writerow([cell_text(cell) for cell in row])
    return result.getvalue()


def translate_text(data, extension, translate):
    text, encoding = decode(data)
    if extension in {".html", ".htm", ".xhtml"}:
        text = re.sub(r"(?i)(<(?:meta\b|\?xml\b)[^>]*?\b(?:charset|encoding)\s*=\s*['\"]?)[\w.-]+",
                      r"\g<1>utf-8", text)
        return translate_html(text, translate).encode("utf-8")
    if extension in {".md", ".markdown"}:
        value = markdown(text, translate)
    elif extension in {".csv", ".tsv"}:
        value = delimited(text, extension, translate)
    else:
        value = "".join(translate(line) for line in text.splitlines(keepends=True))
    return value.encode(encoding)


def part_type(name, extension):
    if extension == ".docx" and re.fullmatch(
        r"word/(?:document|header\d+|footer\d+|footnotes|endnotes)\.xml", name
    ):
        return "word"
    if extension == ".pptx" and re.fullmatch(r"ppt/(?:slides/slide|notesSlides/notesSlide)\d+\.xml", name):
        return "drawing"
    if extension == ".xlsx" and re.fullmatch(r"xl/(?:sharedStrings|worksheets/[^/]+)\.xml", name):
        return "sheet"
    if extension in {".odt", ".ods", ".odp"} and name == "content.xml":
        return "odf"
    if extension == ".epub" and name.lower().endswith((".html", ".xhtml", ".htm")):
        return "html"
    if extension == ".epub" and name.lower().endswith(".ncx"):
        return "nav"
    return None


def translate_document(source: Path, output: Path, status: Path, run, workers=1, learn=None, reverse=False, report=progress):
    extension = source.suffix.lower()
    if extension not in FORMATS:
        raise PaperError("暂不支持此文件格式。")
    translator = Translator(run, None, reverse)

    def render(data, kind):
        def convert(callback):
            if kind in TEXT_TYPES:
                return translate_text(data, kind, callback)
            return xml_part(data, kind, callback)

        if workers > 1 or learn:
            # Collect text first. Only inference is concurrent, never DOM/ZIP edits.
            requests = {}
            def collect(text, *, label_unit=False):
                requests[text, label_unit] = None
                return text
            convert(Translator(collect, None, reverse))
            if learn:
                learn(key[0] for key in requests)
            def infer(key):
                return run(key[0], label_unit=key[1])
            with ThreadPoolExecutor(max_workers=workers) as pool:
                keys = sorted(requests, key=lambda key: -len(key[0]))
                if keys:
                    report(status, stage=f"正在翻译当前部分 · 0 / {len(keys)} 个文本块", percent=0)
                for offset in range(0, len(keys), 48):
                    batch = keys[offset:offset+48]
                    for done, job in enumerate(as_completed([pool.submit(infer, key) for key in batch]), offset+1):
                        job.result()
                        report(status, stage=f"正在翻译当前部分 · {done} / {len(keys)} 个文本块",
                                 percent=done * 100 // len(keys))
        return convert(translator)

    report(status, stage="正在读取文档…")
    if extension in ZIP_TYPES:
        try:
            with ZipFile(source) as original, ZipFile(output, "w") as result:
                for entry in original.infolist():
                    kind = part_type(entry.filename, extension)
                    if entry.flag_bits & 1:
                        raise PaperError("请先解锁受密码保护的文档。")
                    if not kind:
                        with original.open(entry) as data, result.open(copy(entry), "w",
                                                                         force_zip64=entry.file_size >= 2**31) as target:
                            copyfileobj(data, target)
                        continue
                    if entry.file_size > 32 * 1024 * 1024:
                        raise PaperError("文档中的单个文字部分过大。请拆分后再翻译。")
                    data = original.read(entry)
                    if kind == "html":
                        data = render(data, ".html")
                    elif kind:
                        data = render(data, kind)
                    result.writestr(copy(entry), data)
        except (BadZipFile, ExpatError) as exc:
            raise PaperError("无法读取文档包，请确认文件完整且未加密。") from exc
    else:
        output.write_bytes(render(source.read_bytes(), extension))
    if not translator.count:
        raise PaperError("未生成译文。请核对翻译方向，并确认正文是可编辑的文字。图片、公式和代码会保留原样。")
    report(status, stage="已生成同格式译文", percent=100, retained=translator.retained)
