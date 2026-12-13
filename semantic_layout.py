"""Translate compact text boxes as whole units and retain their PDF geometry."""

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pymupdf as pdf


WORDS = re.compile(r"[A-Za-z]+")
PLAIN_LABEL = re.compile(r"[A-Za-z]+(?:[ -][A-Za-z]+){0,2}")
STATUS_LABELS = {"yes", "no", "on", "off", "open", "closed", "keep closed", "enabled",
                 "keep open", "disabled", "true", "false", "pass", "fail", "positive", "negative"}
MATH = re.compile(r"[=<>≤≥∑∫√±^_]|[\u0370-\u03ff]|https?://|\S@\S")


@dataclass
class Replacement:
    index: int
    writer: pdf.TextWriter
    color: tuple


def label(text):
    return bool(PLAIN_LABEL.fullmatch(text)) and (not text.isupper() or text.lower() in STATUS_LABELS)


def get_lines(block):
    return [(pdf.Rect(line["bbox"]), "".join(span["text"] for span in line["spans"]).strip(),
             line["spans"]) for line in block["lines"] if line["dir"] == (1.0, 0.0)
            and line["spans"]]


def display_titles(page):
    if page.number:
        return
    blocks = page.get_text("dict", flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]
    lines = [line for block in blocks if block["type"] == 0 for line in get_lines(block)]
    for rect, text, spans in lines:
        largest = max(span["size"] for span in spans)
        if (rect.y0 > page.rect.height * .28 or largest < max(30, page.rect.width * .06)
                or not re.fullmatch(r"[A-Za-z]{6,}", text) or len(spans) < 2
                or any(span["size"] < largest * .8 or span["color"] != spans[0]["color"]
                       for span in spans)):
            continue
        if any(a["bbox"][2] + largest * .12 < b["bbox"][0]
               for a, b in zip(spans, spans[1:])):
            continue
        baseline = spans[0]["origin"][1]
        top = rect.y0
        for other, _, other_spans in lines:
            if other_spans is spans or not other.intersects(rect):
                continue
            if other.y1 >= baseline - largest * .14:
                break
            top = max(top, other.y1 + largest * .08)
        else:
            strips = [pdf.Rect(span["bbox"][0], baseline - largest * .14,
                               span["bbox"][2], baseline - largest * .06) for span in spans]
            draw_baseline = min(baseline + largest * .19, rect.y1 - largest * .14)
            yield text, rect, strips, draw_baseline, top, pdf.sRGB_to_pdf(spans[0]["color"])


def is_sentence_box(lines, width):
    if not 2 <= len(lines) <= 9:
        return False
    first = lines[0][0]
    size = lines[0][2][0]["size"]
    if any(abs(rect.x0 - first.x0) > size or rect.width > width * 0.58 for rect, _, _ in lines):
        return False
    for (before, _, _), (after, _, _) in zip(lines, lines[1:]):
        if not size * 0.7 < after.y0 - before.y0 < size * 1.8:
            return False
    text = " ".join(text for _, text, _ in lines)
    return (text[-1:] in ".?!" and len(WORDS.findall(text)) >= 6
            and not any(span["flags"] & 1 for _, _, spans in lines for span in spans)
            and not MATH.search(text) and not re.search(r"[\u3400-\u9fff\ue000-\uf8ff]", text))


def units(page):
    blocks = page.get_text("dict", flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]
    short_lines = []
    for block in blocks:
        if block["type"] != 0:
            continue
        lines = get_lines(block)
        if is_sentence_box(lines, page.rect.width):
            emphasis = [span["text"].strip() for _, _, spans in lines for span in spans
                        if span["flags"] & 2 and span["text"].strip()]
            yield lines, False, " | ".join(emphasis)
            continue
        short_lines.extend(line for line in lines if 0 < len(line[1]) <= 32)
    for line in short_lines:
        rect, text, _ = line
        if not label(text):
            continue
        # PDF tables often emit each column as a separate text object.
        neighbors = [other for box, other, _ in short_lines if other != text
                     and abs(box.y0 - rect.y0) < rect.height * 0.35 and not box.intersects(rect)]
        if not neighbors and text.lower() not in STATUS_LABELS:
            continue
        headers = [(box, other) for box, other, _ in short_lines if label(other)
                   and other.lower() not in STATUS_LABELS and 0 < rect.y0 - box.y1 < rect.height * 10
                   and min(abs(rect.x0 - box.x0), abs((rect.x0 + rect.x1 - box.x0 - box.x1) / 2))
                   < rect.height]
        if headers:
            neighbors.insert(0, max(headers, key=lambda pair: pair[0].y1)[1])
        yield [line], True, " | ".join(neighbors)


def fit(page_rect, rect, text, font, size, label_unit):
    for scale in (1, .93, .86, .79, .72):
        point = size * scale
        if label_unit:
            length = font.text_length(text, fontsize=point)
            if length <= rect.width:
                writer = pdf.TextWriter(page_rect)
                writer.append((rect.x0, rect.y1 - rect.height * 0.23), text,
                              font=font, fontsize=point)
                return writer
            continue
        # CJK can wrap between characters, but ASCII terminology and numbers move as a unit.
        tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9.,%/+\-]*|\s+|.", text)
        segments = []
        current = ""
        for token in tokens:
            if (current and token not in "。？！；：，、）》”’"
                    and font.text_length(current + token, fontsize=point) > rect.width):
                segments.append(current.strip())
                current = ""
            current += token
        if current.strip():
            segments.append(current.strip())
        step = point * 1.18
        if ((len(segments) - 1) * step + point * 1.06 > rect.height
                or any(font.text_length(line, fontsize=point) > rect.width for line in segments)):
            continue
        writer = pdf.TextWriter(page_rect)
        for index, line in enumerate(segments):
            writer.append((rect.x0, rect.y0 + point + index * step), line,
                          font=font, fontsize=point)
        return writer
    return None


def prepare(source, working: Path, font_folder: Path, translate, report=None, workers=1):
    fonts = [pdf.Font(fontfile=str(font_folder / f"SourceHanSansCN-{weight}.ttf"))
             for weight in ("Regular", "Bold")]
    replacements = []
    cache = {}
    with pdf.open(source) as document, ThreadPoolExecutor(max_workers=workers) as pool:
        for index, page in enumerate(document):
            if report:
                report(index + 1, len(document))
            if page.rotation or any(page.annots(types=(pdf.PDF_ANNOT_REDACT,))):
                continue
            links = [item["from"] for item in page.get_links()]
            title_strips = []
            for word, area, strips, baseline, top, color in display_titles(page):
                if any(strip.intersects(link) for strip in strips for link in links):
                    continue
                rendered = translate(word)
                if not re.search(r"[\u3400-\u9fff]", rendered) or "\n" in rendered:
                    continue
                font = fonts[1]
                point = min((baseline - top) / font.ascender,
                            area.width / font.text_length(rendered, fontsize=1))
                if point < 18:
                    continue
                writer = pdf.TextWriter(page.rect)
                left = (area.x0 + area.x1 - font.text_length(rendered, fontsize=point)) / 2
                writer.append((left, baseline), rendered, font=font, fontsize=point)
                for strip in strips:
                    page.add_redact_annot(strip, fill=False, cross_out=False)
                title_strips.extend(strips)
                replacements.append(Replacement(index, writer, color))
            # Only strings cross thread boundaries. MuPDF edits stay sequential.
            ready = []
            for lines, label_unit, context in units(page):
                rects = [rect for rect, _, _ in lines]
                if any(rect.intersects(region) for rect in rects for region in links + title_strips):
                    continue
                text = " ".join(text for _, text, _ in lines)
                key = (text, label_unit, context)
                if key not in cache:
                    cache[key] = pool.submit(translate, text, label_unit=label_unit, context=context)
                ready.append((lines, rects, key))
            for lines, rects, key in ready:
                text, label_unit, context = key
                rendered = cache[key].result()
                if rendered == text:
                    continue
                area = pdf.Rect(rects[0])
                for rect in rects[1:]:
                    area.include_rect(rect)
                span = lines[0][2][0]
                color = pdf.sRGB_to_pdf(span["color"])
                writer = fit(page.rect, area, rendered, fonts[bool(span["flags"] & 16)],
                             span["size"], label_unit)
                if writer is None:
                    continue
                for rect in rects:
                    page.add_redact_annot(rect, fill=False, cross_out=False)
                replacements.append(Replacement(index, writer, color))
            if any(item.index == index for item in replacements):
                page.apply_redactions(images=0, graphics=0, text=0)
        if not replacements:
            return source, replacements
        prepared = working / "semantic-source.pdf"
        document.save(prepared, garbage=1, deflate=True)
        return prepared, replacements


def finish(rendered, output, replacements):
    with pdf.open(rendered) as document:
        for item in replacements:
            item.writer.write_text(document[item.index], color=item.color)
        document.subset_fonts()
        document.save(output, garbage=3, deflate=True)
