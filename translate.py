"""Create a searchable bilingual PDF using local English–Chinese inference."""

import json
import os
import re
import sys
import traceback
from collections import Counter
from dataclasses import dataclass
from pathlib import Path


class PaperError(Exception):
    pass


def progress(path, **state):
    incoming = path.with_suffix(".new")
    incoming.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    try:
        incoming.replace(path)
    except PermissionError:
        # Zotero may have the previous progress file open during polling.
        if "error" in state:
            raise


@dataclass
class Block:
    box: tuple
    text: str
    heading: bool


HEADINGS = {
    "abstract": "摘要",
    "introduction": "引言",
    "background": "背景",
    "related work": "相关工作",
    "llm routing": "大语言模型路由",
    "problem formulation": "问题定义",
    "method": "方法",
    "methodology": "研究方法",
    "results": "结果",
    "experiments": "实验",
    "discussion": "讨论",
    "limitations": "局限性",
    "conclusion": "结论",
    "conclusions": "结论",
    "references": "参考文献",
    "acknowledgments": "致谢",
    "acknowledgements": "致谢",
    "appendix": "附录",
}
LOOP = re.compile(r"([^\s]{1,14})(?:\s*\1){4,}")
ACRONYM = re.compile(r"(?<!\()\bLLMs\b", re.I)


def paper_blocks(page, pdf):
    data = page.get_text("dict", flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)
    blocks = []
    for raw in data["blocks"]:
        if raw["type"] != 0:
            continue
        lines = []
        for line in raw["lines"]:
            if abs(line["dir"][1]) > 0.25:
                continue
            text = "".join(span["text"] for span in line["spans"]).strip()
            if text:
                lines.append(text)
        text = re.sub(r"\s+", " ", " ".join(lines)).strip()
        text = re.sub(r"(?<=[A-Za-z]{2})- (?=[a-z]{2})", "", text)
        letters = sum(map(len, re.findall(r"[A-Za-z]{2,}", text)))
        if not letters or (letters < 12 and letters < len(text) / 3):
            continue
        heading = len(lines) <= 2 and len(text) <= 130 and (
            text.lower() in HEADINGS
            or bool(re.match(r"^(?:\d+(?:\.\d+)*\.?\s+|Abstract\b|References\b|Acknowledg)", text, re.I))
            or any("bold" in s["font"].lower() and s["size"] >= 13 for line in raw["lines"] for s in line["spans"])
        )
        blocks.append(Block(tuple(raw["bbox"]), text, heading))

    midpoint = page.rect.width / 2
    left = [b for b in blocks if b.box[2] < midpoint + 6 and b.box[2] - b.box[0] >= 120]
    right = [b for b in blocks if b.box[0] > midpoint - 6 and b.box[2] - b.box[0] >= 120]
    if not any(min(l.box[3], r.box[3]) - max(l.box[1], r.box[1]) > 18 for l in left for r in right):
        return sorted(blocks, key=lambda b: (b.box[1], b.box[0]))

    def column(b):
        if b.box[2] < midpoint + 6:
            return 0
        if b.box[0] > midpoint - 6:
            return 1
        return 2

    ordered = []
    pending = []
    for block in sorted(blocks, key=lambda b: (b.box[1], b.box[0])):
        if column(block) == 2:
            ordered.extend(sorted(pending, key=lambda b: (column(b), b.box[1])))
            pending.clear()
            ordered.append(block)
        else:
            pending.append(block)
    ordered.extend(sorted(pending, key=lambda b: (column(b), b.box[1])))
    return ordered


class LocalTranslator:
    def __init__(self, model):
        import ctranslate2
        import sentencepiece
        from opencc import OpenCC

        self.tokenizer = sentencepiece.SentencePieceProcessor(model_file=str(model / "sentencepiece.model"))
        self.convert = OpenCC("t2s").convert
        supported = ctranslate2.get_supported_compute_types("cpu")
        compute = "int8" if "int8" in supported else "float32"
        self.engine = ctranslate2.Translator(
            str(model / "model"), device="cpu", compute_type=compute,
            intra_threads=min(6, max(1, (os.cpu_count() or 2) - 2))
        )

    def split(self, text):
        limit = 168
        parts = []
        current = []
        prepared = ACRONYM.sub("large language models", text)
        for sentence in re.split(r"(?<=[.!?;])\s+(?=[A-Z(])", prepared):
            pieces = self.tokenizer.encode(sentence, out_type=str)
            if len(pieces) > limit:
                if current:
                    parts.append(current)
                    current = []
                parts.extend(pieces[i:i + limit] for i in range(0, len(pieces), limit))
            elif len(current) + len(pieces) > limit:
                parts.append(current)
                current = pieces
            else:
                current.extend(pieces)
        if current:
            parts.append(current)
        return parts

    def translate(self, blocks):
        parts = []
        ranges = {}
        texts = [b.text for b in blocks]
        for index, text in enumerate(texts):
            match = re.fullmatch(r"(\d+(?:\.\d+)*\.?\s+)?([A-Za-z ]+)", text)
            heading = match and HEADINGS.get(match[2].strip().lower())
            if heading:
                texts[index] = (match[1] or "") + heading
                continue
            if re.match(r"^(?:Published as a conference paper at|arXiv:)", text, re.I):
                continue
            start = len(parts)
            parts.extend(self.split(text))
            ranges[index] = (start, len(parts))
        if parts:
            predictions = self.engine.translate_batch(
                parts, batch_type="tokens", max_batch_size=640,
                beam_size=3, max_input_length=192, max_decoding_length=240,
                no_repeat_ngram_size=5, repetition_penalty=1.16,
            )
            for index, (start, end) in ranges.items():
                combined = " ".join(self.tokenizer.decode(p.hypotheses[0]) for p in predictions[start:end])
                combined = re.sub(r"\s+", " ", combined.replace("▁", " ")).strip()
                if not combined or LOOP.search(combined) or len(combined) > len(texts[index]) * 2 + 45:
                    texts[index] = "【译文异常，保留原文】 " + texts[index]
                else:
                    texts[index] = self.convert(combined)
        return texts


def wrapped(text, font, size, width):
    line = ""
    length = 0.0
    for token in re.findall(r"[\x21-\x7e]+|\s+|.", text):
        token_width = font.text_length(token, fontsize=size)
        if token_width > width:
            tokens = token
        else:
            tokens = (token,)
        for piece in tokens:
            if len(tokens) > 1:
                token_width = font.text_length(piece, fontsize=size)
            if line and length + token_width > width:
                yield line.rstrip()
                line, length = "", 0.0
            if line or not piece.isspace():
                line += piece
                length += token_width
    if line:
        yield line.rstrip()


INK = (0.10, 0.16, 0.22)
MUTED = (0.30, 0.37, 0.44)
ACCENT = (0.10, 0.30, 0.43)
RULE = (0.83, 0.86, 0.89)


def draw_spread(document, source, page_index, blocks, translations, font, pdf):
    original = source[page_index]
    slot_width, min_height, gutter, border = 608, 925, 24, 24
    source_height = original.rect.height * slot_width / original.rect.width
    height = min(1020, max(min_height, source_height + 100))
    right = border + slot_width + gutter
    width = right + slot_width + border
    body_left, body_top = right + 26, 86
    body_width = slot_width - 52
    body_bottom = height - 48
    continuation = 0

    def start_page():
        target = document.new_page(width=width, height=height)
        target.draw_rect(pdf.Rect(border, 56, border + slot_width, height - 35), color=RULE, width=0.6)
        target.draw_rect(pdf.Rect(right, 56, right + slot_width, height - 35), color=RULE, width=0.6)
        try:
            target.show_pdf_page(pdf.Rect(border + 3, 59, border + slot_width - 3, height - 38), source, page_index)
        except ValueError as error:
            if "nothing to show" not in str(error).lower():
                raise
        writer = pdf.TextWriter(target.rect, color=MUTED)
        writer.append((border, 39), f"英文原文  /  第 {page_index + 1} 页", font=font, fontsize=12)
        label = "简体中文译文"
        if continuation:
            label += f"  /  续 {continuation}"
        writer.append((right, 39), label, font=font, fontsize=12)
        writer.append((right, height - 19), "本地机器翻译  ·  图表和公式可对照左侧原文", font=font, fontsize=9)
        writer.write_text(target)
        return target, pdf.TextWriter(target.rect), body_top

    target, writer, y = start_page()
    if not blocks:
        writer.append((body_left, y), "本页没有可提取的正文。请查看左侧原页。", font=font, fontsize=13)
        writer.write_text(target, color=MUTED)
        return
    for block, translation in zip(blocks, translations):
        size = 15 if block.heading else 13
        line_height = 22 if block.heading else 19
        color = ACCENT if block.heading else INK
        lines = list(wrapped(translation, font, size, body_width))
        for line in lines:
            if y > body_bottom:
                continuation += 1
                target, writer, y = start_page()
            writer.append((body_left, y), line, font=font, fontsize=size)
            writer.write_text(target, color=color)
            writer = pdf.TextWriter(target.rect)
            y += line_height
        y += 7


def translate(input_path, output, status, model):
    import pymupdf

    with pymupdf.open(input_path) as source:
        if not source.is_pdf or source.page_count == 0:
            raise PaperError("这个附件没有可读取的 PDF 页面。")
        if source.needs_pass:
            raise PaperError("这个 PDF 需要密码。请先另存为可打开的副本。")
        count = source.page_count
        progress(status, page=0, total=count)
        extracted = [paper_blocks(page, pymupdf) for page in source]
        recurring = Counter(
            b.text for blocks in extracted for b in blocks
            if len(b.text) <= 140 and b.box[1] < 85
        )
        extracted = [
            [b for b in blocks if b.box[1] >= 85 or recurring[b.text] < 3]
            for blocks in extracted
        ]
        if not any(re.search(r"[A-Za-z]{2}", block.text) for blocks in extracted for block in blocks):
            raise PaperError("没有检测到可翻译的英文文字。扫描件需要先做 OCR 文字识别。")

        translator = LocalTranslator(model)
        font = pymupdf.Font("cjk")
        with pymupdf.open() as document:
            toc = []
            for index, blocks in enumerate(extracted):
                toc.append([1, f"原文第 {index + 1} 页", document.page_count + 1])
                translations = translator.translate(blocks)
                draw_spread(document, source, index, blocks, translations, font, pymupdf)
                progress(status, page=index + 1, total=count)
            document.set_toc(toc)
            title = source.metadata.get("title") or input_path.stem
            document.set_metadata({"title": f"{title} · 中英对照", "producer": "论文离线译"})
            document.subset_fonts()
            document.save(output, garbage=4, deflate=True, use_objstms=1)


if __name__ == "__main__":
    source, output, status, model = map(Path, sys.argv[1:])
    try:
        translate(source, output, status, model)
    except PaperError as error:
        progress(status, error=str(error), retryable=False)
        sys.exit(2)
    except Exception:
        (status.parent / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        progress(status, error="本地翻译组件处理失败。请重试，或查看 Zotero 的错误日志。")
        sys.exit(1)
