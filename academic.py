"""Layout-preserving English-to-Chinese PDF translation worker."""

import asyncio
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from fetch_asset import MODEL_MIRROR, MODEL_NAME, MODEL_SHA, MODEL_SIZE, MODEL_URL, digest, fetch
from translate import HEADINGS, Block, LocalTranslator, PaperError, progress


TERMS = {
    "sound-recognition": "声音识别",
    "sound recognition": "声音识别",
    "confidence interval": "置信区间",
    "large language model": "大语言模型",
    "language model": "语言模型",
    "preference data": "偏好数据",
    "human preference": "人类偏好",
    "data augmentation": "数据增强",
    "routing": "路由",
    "router": "路由器",
    "benchmark": "基准测试",
    "training framework": "训练框架",
    "throughput": "吞吐量",
    "latency": "延迟",
    "out-of-domain": "域外",
    "generalization": "泛化",
    "ablation study": "消融实验",
    "baseline": "基线",
    "ground truth": "真实标签",
    "statistical significance": "统计显著性",
    "statistically significant": "具有统计显著性",
    "standard deviation": "标准差",
    "randomized controlled trial": "随机对照试验",
    "treatment effect": "处理效应",
    "covariate": "协变量",
    "distribution shift": "分布偏移",
    "sensitivity analysis": "敏感性分析",
    "regularization": "正则化",
    "cross-validation": "交叉验证",
    "finite element method": "有限元法",
    "boundary condition": "边界条件",
    "hazard ratio": "风险比",
    "odds ratio": "比值比",
    "intention-to-treat": "意向性治疗",
    "observational study": "观察性研究",
    "causal effect": "因果效应",
    "mixed-layer depth": "混合层深度",
    "thermocline": "温跃层",
    "internal wave": "内波",
    "internal tide": "内潮",
    "luzon strait": "吕宋海峡",
    "dongsha plateau": "东沙台地",
    "continental slope": "大陆坡",
    "tidal current": "潮流",
    "oceanography": "海洋学",
    "semidiurnal tide": "半日潮",
    "diurnal tide": "全日潮",
    "rotational dispersion": "旋转色散",
    "nonhydrostatic": "非静力",
    "trapped core": "滞留核心",
    "pilot whale": "领航鲸",
    "submarine ridge": "海脊",
    "yield strength": "屈服强度",
    "elongation at break": "断裂伸长率",
    "tensile strength": "抗拉强度",
    "elastic modulus": "弹性模量",
    "call percentage": "调用比例",
    "call-performance threshold": "调用性能阈值",
    "matrix factorization": "矩阵分解",
    "causal llm classifier": "因果语言模型分类器",
}
MARKERS = re.compile(r"</?b\d+>|\{\{?v?\d+\}?\}|\[\d+(?:\s*[,–-]\s*\d+)*\]")
BROKEN_MARKUP = re.compile(
    r"</|<\s*b\d+\b|(?<![\w/])/b\d+\b|【原文(?:开始|结束)】"
    r"|文档题目仅供参考|术语参考|译文正文|只输出译文|不要额外解释|仅供判断含义"
)
NUMBER = re.compile(r"(?<![A-Za-z0-9])[-−+]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*[%％]|[kKMB](?![A-Za-z0-9]))?")
SI_UNIT = r"(?:ppm|ppb|ppt|°\s*[CF]|%|％|[µμncmkMG]?(?:m|g|L|s|Pa|Hz|mol|J|W|V|A|N|eV)|dB|K)"
MEASUREMENT_ONLY = re.compile(rf"^(?:\s*[+−-]?\d+(?:,\d{{3}})*(?:\.\d+)?\s*{SI_UNIT}\s*)+$")
FIXED_LABELS = {"yes": "是", "no": "否", "keep closed": "保持关闭", "keep open": "保持开启"}
ACOUSTIC_CONTEXT = re.compile(r"\b(?:audio|sound|sounds|acoustic|recording|recordings)\b")
PHYSICAL_CONTROL = re.compile(r"\b(?:roof|door|window|valve|lid|hatch|shutter|gate)\b", re.I)
HEADING = re.compile(r"(?P<left>(?:<b\d+>)*)(?P<number>(?:\d+(?:\.\d+)*\.?\s+)?)(?P<label>[A-Za-z ]+)(?P<right>(?:</b\d+>)*)")
RUN_IN_HEADINGS = ("abstract", "introduction", "background", "methods", "results",
                   "discussion", "conclusion", "conclusions", "keywords")
RUN_IN_LABELS = {**HEADINGS, "methods": "方法", "keywords": "关键词"}
COMPACT_HEADINGS = {word.replace(" ", ""): label for word, label in RUN_IN_LABELS.items()}
INLINE_HEADING = re.compile(
    r"(?P<left>(?:<b\d+>)*)\s*(?P<label>"
    + "|".join(r"\s*".join(word) for word in RUN_IN_HEADINGS)
    + r")\s*[.:](?=\s|<|$)(?P<right>(?:\s*</b\d+>)*)\s*", re.I
)
EXACT_TERMS = {"oceanography": "海洋学", "oceanographer": "海洋学家", "oceanographers": "海洋学家"}
SENTENCE_BREAK = re.compile(r"(?<!\b[A-Za-z]\.)(?<!\bet al\.)(?<!\bFig\.)(?<=[.!?])\s+(?=[A-Z])")


def paragraph_chunks(text):
    sentences = SENTENCE_BREAK.split(text)
    chunks = []
    pending = []
    length = 0
    for sentence in sentences:
        if pending and length + len(sentence) > 680:
            chunks.append((" ".join(pending), pending[-1]))
            pending = []
            length = 0
        pending.append(sentence)
        length += len(sentence) + 1
    if pending:
        chunks.append((" ".join(pending), pending[-1]))
    return chunks


class ModelDownloadError(RuntimeError):
    pass


def engine_binary(root):
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    machine = ctypes.c_ushort()
    native = ctypes.c_ushort()
    kernel.IsWow64Process2.argtypes = (wintypes.HANDLE, ctypes.POINTER(ctypes.c_ushort), ctypes.POINTER(ctypes.c_ushort))
    if not kernel.IsWow64Process2(kernel.GetCurrentProcess(), ctypes.byref(machine), ctypes.byref(native)):
        raise ctypes.WinError(ctypes.get_last_error())
    architecture = {0xAA64: "arm64", 0x8664: "x64"}.get(native.value)
    if not architecture:
        raise PaperError("学术翻译目前支持 64 位 Windows（ARM64 或 x64）。")
    path = root / "llama" / architecture / "llama-server.exe"
    if not path.is_file():
        raise PaperError("离线学术翻译组件缺失，请重新安装插件。")
    return path


def bind_process_lifetime(process):
    """Terminate the inference server even if Zotero forcibly cancels Python."""
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD),
        ]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BasicLimits), ("IoInfo", ctypes.c_uint64 * 6),
                    ("MemoryInfo", ctypes.c_size_t * 4)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.CreateJobObjectW(None, None)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    limits = ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = 0x2000
    if not (kernel.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits))
            and kernel.AssignProcessToJobObject(handle, int(process._handle))):
        error = ctypes.WinError(ctypes.get_last_error())
        kernel.CloseHandle(handle)
        raise error
    return lambda: kernel.CloseHandle(handle)


class Inference:
    def __init__(self, port, key):
        self.address = f"http://127.0.0.1:{port}"
        self.key = key
        self.client = build_opener(ProxyHandler({}))
        self.document_context = ""

    def call(self, route, payload=None, timeout=10):
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = Request(self.address + route, data=data, headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {self.key}",
        })
        with self.client.open(request, timeout=timeout) as response:
            return json.load(response)

    def translate(self, text, *, label_unit=False, context="", preceding=None):
        plain = text.strip()
        if plain.casefold() in EXACT_TERMS:
            return EXACT_TERMS[plain.casefold()]
        if MEASUREMENT_ONLY.fullmatch(plain):
            return text
        if label_unit and plain.casefold() in FIXED_LABELS:
            return FIXED_LABELS[plain.casefold()]
        if label_unit and PHYSICAL_CONTROL.search(context):
            if plain.casefold() in ("open", "closed"):
                return "开启" if plain.casefold() == "open" else "关闭"
        if re.fullmatch(r"<b\d+>\s*Points?\)", plain, flags=re.I):
            return MARKERS.match(plain)[0] + " 分)"
        heading = HEADING.fullmatch(text.strip())
        if heading:
            name = " ".join(heading["label"].lower().split())
            label = RUN_IN_LABELS.get(name)
            if label is None:
                label = COMPACT_HEADINGS.get(name.replace(" ", ""))
            if label:
                return heading["left"] + heading["number"] + label + heading["right"]
        inline = INLINE_HEADING.match(plain) if not label_unit else None
        prefix = ""
        body = text
        if inline:
            label = RUN_IN_LABELS[re.sub(r"\s+", "", inline["label"]).lower()]
            prefix = inline["left"] + label
            body = plain[inline.end():]
            closing = re.sub(r"\s+", "", inline["right"])
            if not MARKERS.sub("", body).strip():
                return prefix + closing + body
            prefix += "：" + closing
        if not label_unit and preceding is None and len(body) > 1050 and not MARKERS.search(body):
            chunks = paragraph_chunks(body)
            if len(chunks) > 1:
                chinese = []
                previous = ""
                for chunk, last_sentence in chunks:
                    translated = self.translate(chunk, context=context, preceding=previous)
                    if translated == chunk:
                        break
                    if translated and translated[-1] not in "。！？.!?）”’":
                        translated += {".": "。", "!": "！", "?": "？"}.get(chunk[-1], "")
                    chinese.append(translated)
                    previous = last_sentence
                else:
                    return prefix + "".join(chinese)
        lowered = body.casefold()
        terms = [f"{source} 翻译成 {target}" for source, target in TERMS.items()
                 if re.search(r"(?<![a-z])" + re.escape(source) + r"(?:s|es)?(?![a-z])", lowered)]
        acoustic_label = ("alarm" in context.casefold().split(" | ")
                          and bool(re.search(r"\balarm\b", lowered))
                          and bool(ACOUSTIC_CONTEXT.search(lowered)))
        if acoustic_label:
            terms.append("作为声音分类标签的 alarm 翻译成 警报声")
        glossary = "\n".join(terms)
        protected = MARKERS.findall(body)
        notes = []
        if len(self.document_context.split()) >= 3:
            notes.append(f"文档题目仅供参考：{self.document_context}")
        if context:
            kind = "表头及相邻单元格" if label_unit else "原文强调的词或标签"
            notes.append(f"{kind}，仅供判断含义：{context[:200]}")
        if preceding:
            notes.append(f"上一句仅供衔接和判断指代，不要重复翻译：{preceding[-320:]}")
        if glossary:
            notes.append(f"术语参考：\n{glossary}")
        mode = ("译文为简短表头或状态标签，保留原意。" if label_unit
                else "按完整句意组织中文，核对主语、动作发出者与承受者，准确保留因果方向、否定、条件、比较和指代。")
        instruction = (
            f"将以下文本翻译为简体中文，只输出译文。{mode}"
            "使用自然严谨的学术中文。保留数字、单位、引文编号、公式和格式占位符："
        )
        max_tokens = min(2300, max(96, len(text) * 3 // 4 + 80))
        for attempt in range(2):
            guidance = "\n".join(notes) + "\n\n" if notes else ""
            if attempt:
                guidance += "逐句核对，每个数值及符号都必须保留。\n"
                if protected:
                    guidance += "逐字保留下列占位符：" + json.dumps(protected, ensure_ascii=False) + "\n"
            request = guidance + instruction + "\n" + body
            response = self.call("/v1/chat/completions", {
                "messages": [{"role": "user", "content": request}],
                "temperature": 0 if attempt == 0 else 0.25,
                "max_tokens": max_tokens,
            }, timeout=240)
            choice = response["choices"][0]
            value = choice["message"]["content"].strip()
            if "dongsha plateau" in lowered:
                value = re.sub(r"东沙(?:高原|高地|平台)", "东沙台地", value)
            if "nonhydrostatic" in lowered:
                value = value.replace("非非静力", "非静力")
            if acoustic_label:
                value = re.sub(r"闹钟(?:声)?|警报(?!声)|报警声", "警报声", value)
            if (choice.get("finish_reason") != "length" and re.search(r"[\u3400-\u9fff]", value)
                    and (not acoustic_label or "警报声" in value)
                    and not BROKEN_MARKUP.search(MARKERS.sub("", value))
                    and value.count("→") == body.count("→")
                    and sorted(MARKERS.findall(value)) == sorted(protected)
                    and measurements(value) == measurements(body)):
                return prefix + value
        return text


def measurements(text):
    clean = MARKERS.sub("", text)
    return Counter(re.sub(r"[\s,]", "", value).replace("％", "%").replace("−", "-").casefold()
                   for value in NUMBER.findall(clean))


@contextmanager
def local_inference(root, model, folder):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    key = secrets.token_hex(24)
    executable = engine_binary(root)
    args = [str(executable), "--model", str(model), "--host", "127.0.0.1", "--port", str(port),
            "--api-key", key, "--threads", str(min(8, os.cpu_count() or 4)),
            "--ctx-size", "8192", "--parallel", "1", "--no-webui", "--no-warmup"]
    with (folder / "inference.log").open("wb") as log:
        process = subprocess.Popen(args, cwd=executable.parent, creationflags=subprocess.CREATE_NO_WINDOW,
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        close_job = None
        try:
            close_job = bind_process_lifetime(process)
            inference = Inference(port, key)
            deadline = time.monotonic() + 90
            while process.poll() is None and time.monotonic() < deadline:
                try:
                    if inference.call("/health", timeout=2).get("status") == "ok":
                        break
                except (URLError, TimeoutError):
                    pass
                time.sleep(0.25)
            else:
                raise PaperError("学术模型启动失败，请确认磁盘空间和 Windows 芯片架构。")
            yield inference
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
            if close_job:
                close_job()


def prepare_model(root, status):
    model = root / "academic-model" / MODEL_NAME
    verified = model.with_suffix(".verified")

    def model_stamp():
        details = model.stat()
        return f"{MODEL_SHA} {details.st_size} {details.st_mtime_ns}"

    if model.is_file() and model.stat().st_size == MODEL_SIZE:
        if verified.is_file() and verified.read_text(encoding="ascii").strip() == model_stamp():
            return model
        if digest(model) == MODEL_SHA:
            verified.write_text(model_stamp(), encoding="ascii")
            return model
    try:
        progress(status, stage="正在下载学术翻译模型（首次约 1.35 GB）", percent=0)
        fetch(MODEL_MIRROR, model, MODEL_SIZE, MODEL_SHA, lambda n, total: progress(
            status, stage="正在下载学术翻译模型（首次约 1.35 GB）", percent=round(n * 100 / total)),
            mirror=MODEL_URL)
        verified.write_text(model_stamp(), encoding="ascii")
    except OSError as error:
        raise ModelDownloadError("学术模型下载中断。点击重试可继续下载已完成分段之后的内容。") from error
    return model


async def translate_layout(source, output, status, translator, *, semantic=False):
    from babeldoc.docvision.doclayout import OnnxModel
    from babeldoc.format.pdf.high_level import async_translate
    from babeldoc.format.pdf.translation_config import TranslationConfig, WatermarkOutputMode
    from babeldoc.translator.translator import BaseTranslator, set_translate_rate_limiter

    class Adapter(BaseTranslator):
        name = "paper-zh-local"
        translated = 0
        retained = 0

        def do_llm_translate(self, text, rate_limit_params=None):
            # Use BabelDOC's paragraph and formula reconstruction directly.
            raise NotImplementedError

        def do_translate(self, text, rate_limit_params=None):
            if not re.search(r"[A-Za-z]{2}", text):
                return text
            result = translator(text)
            if re.search(r"[\u3400-\u9fff]", result) and result != text:
                self.translated += 1
            elif len(re.findall(r"\b[A-Za-z]+\b", text)) >= 8:
                self.retained += 1
            return result

    progress(status, stage="正在分析分栏、图表和公式…")
    set_translate_rate_limiter(12)
    adapter = Adapter("en", "zh-CN", True)
    with tempfile.TemporaryDirectory(prefix="layout-", dir=output.parent,
                                     ignore_cleanup_errors=True) as working:
        layout_source, replacements = source, []
        if semantic:
            from semantic_layout import prepare

            progress(status, stage="正在按完整句和表格单元整理原文…")
            layout_source, replacements = prepare(
                source, Path(working), Path(os.environ["PAPER_ZH_LAYOUT_CACHE"]) / "fonts", translator
            )
        config = TranslationConfig(
            translator=adapter, input_file=layout_source, lang_in="en", lang_out="zh-CN",
            doc_layout_model=OnnxModel.from_pretrained(), output_dir=working, no_dual=True,
            min_text_length=2,
            use_rich_pbar=False, qps=1, pool_max_workers=1, auto_extract_glossary=False,
            watermark_output_mode=WatermarkOutputMode.NoWatermark, report_interval=0.35,
        )
        last_percent = -1
        async for event in async_translate(config):
            kind = event["type"]
            if kind.startswith("progress") and "overall_progress" in event:
                percent = min(99, round(event["overall_progress"]))
                if percent != last_percent:
                    progress(status, stage="正在翻译并保留原版式", percent=percent)
                    last_percent = percent
            elif kind == "error":
                raise RuntimeError(str(event.get("error") or "Layout translation failed"))
            elif kind == "finish":
                rendered = event["translate_result"].mono_pdf_path
                if not rendered or not (adapter.translated or replacements):
                    raise PaperError("未生成原版式译文，请确认 PDF 含有可选中的文字。")
                verify_layout(source, rendered)
                if replacements:
                    from semantic_layout import finish

                    finish(rendered, output, replacements)
                    verify_layout(source, output)
                else:
                    shutil.copyfile(rendered, output)
                progress(status, stage="原版式译文已生成", percent=100, retained=adapter.retained)
                return
        raise RuntimeError("Layout engine exited without a result")


def verify_layout(source, rendered):
    import pymupdf

    with pymupdf.open(source) as original, pymupdf.open(rendered) as result:
        if len(original) != len(result):
            raise RuntimeError("Translated page count differs from the original")
        for before, after in zip(original, result):
            if abs(before.rect.width - after.rect.width) > 0.5 or abs(before.rect.height - after.rect.height) > 0.5:
                raise RuntimeError(f"Page {before.number + 1} size differs from the original")


def main(source, output, status, root, quick=False):
    if source.suffix.lower() != ".pdf":
        from document_formats import FORMATS, translate_document

        if source.suffix.lower() not in FORMATS:
            raise PaperError("暂不支持此文件格式。")
        model = prepare_model(root.parent / "resources", status)
        progress(status, stage="正在加载离线学术模型…")
        with local_inference(root, model, status.parent) as engine:
            translate_document(source, output, status, engine.translate)
        return

    import pymupdf

    progress(status, stage="正在读取 PDF…")
    with pymupdf.open(source) as pdf:
        if pdf.needs_pass:
            raise PaperError("请先解锁加密 PDF，再生成原版式译文。")
        if not any(re.search(r"[A-Za-z]{3}", p.get_text()) for p in pdf):
            raise PaperError("PDF 没有可用的英文文字层，请先进行 OCR。")
        title = (pdf.metadata.get("title") or source.stem)[:240]
    resources = root.parent / "resources"
    cache = resources / "layout-cache"
    seed = root / "layout-seed"
    progress(status, stage="正在准备版面识别组件…")
    if seed.is_dir():
        for asset in seed.rglob("*"):
            if asset.is_file():
                target = cache / asset.relative_to(seed)
                if not target.is_file():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(asset, target)
    os.environ["PAPER_ZH_LAYOUT_CACHE"] = str(cache)
    if quick:
        engine = LocalTranslator(root / "model")
        translate = lambda text: engine.translate([Block((), text, False)])[0]
        asyncio.run(translate_layout(source, output, status, translate))
        return
    model = prepare_model(resources, status)
    progress(status, stage="正在加载离线学术模型…")
    with local_inference(root, model, status.parent) as engine:
        engine.document_context = title
        asyncio.run(translate_layout(source, output, status, engine.translate, semantic=True))


if __name__ == "__main__":
    source, output, status, root = map(Path, sys.argv[1:5])
    try:
        main(source, output, status, root, quick="--quick" in sys.argv[5:])
    except PaperError as error:
        progress(status, error=str(error), retryable=False)
        sys.exit(2)
    except ModelDownloadError as error:
        progress(status, error=str(error), retryable=True)
        sys.exit(3)
    except Exception:
        (status.parent / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        try:
            stage = json.loads(status.read_text(encoding="utf-8")).get("stage")
        except (OSError, ValueError):
            stage = None
        message = f"翻译在「{stage.rstrip('…。')}」阶段失败。" if stage else "原版式翻译失败。"
        progress(status, error=message + "错误详情已保存在 Zotero 的插件运行日志。", retryable=True)
        sys.exit(1)
