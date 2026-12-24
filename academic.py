"""Layout-preserving English-to-Chinese PDF translation worker."""

import asyncio
from decimal import Decimal
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Lock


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
from contextlib import contextmanager, ExitStack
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
    "call fraction": "调用比例",
    "call-performance threshold": "调用性能阈值",
    "matrix factorization": "矩阵分解",
    "causal llm classifier": "因果语言模型分类器",
}
# Prefer a complete term over a shorter expression inside it.
TERMS.update({
    "difference-in-differences": "双重差分",
    "difference in differences": "双重差分",
    "instrumental variable": "工具变量",
    "regression discontinuity design": "断点回归设计",
    "fixed effects": "固定效应",
    "propensity score": "倾向评分",
    "statistically significant difference": "有统计学意义的差异",
    "risk ratio": "相对风险",
    "false discovery rate": "错误发现率",
    "standard error": "标准误",
    "confidence level": "置信水平",
    "effect size": "效应量",
    "null hypothesis": "原假设",
    "gene expression": "基因表达",
    "single-cell RNA sequencing": "单细胞RNA测序",
    "protein folding": "蛋白质折叠",
    "binding affinity": "结合亲和力",
    "power spectral density": "功率谱密度",
    "fast Fourier transform": "快速傅里叶变换",
    "signal-to-noise ratio": "信噪比",
    "partial differential equation": "偏微分方程",
    "mass transfer": "传质",
    "heat flux": "热通量",
    "thermal conductivity": "热导率",
    "fracture toughness": "断裂韧性",
    "band gap": "带隙",
    "redshift": "红移",
    "emission line": "发射线",
    "stellar mass": "恒星质量",
    "luminosity distance": "光度距离",
    "sea surface temperature": "海表温度",
    "dissolved oxygen": "溶解氧",
    "buoyancy frequency": "浮力频率",
    "continental shelf": "大陆架",
    "internal solitary wave": "内孤立波",
    "eddy kinetic energy": "涡动动能",
    "geostrophic current": "地转流",
    "retrieval-augmented generation": "检索增强生成",
    "attention mechanism": "注意力机制",
    "loss function": "损失函数",
    "domain adaptation": "领域自适应",
    "reinforcement learning": "强化学习",
    "fine-tuning": "微调",
})
TERM_LOOKUP = {k.casefold(): v for k, v in TERMS.items()}
TERM_PATTERN = re.compile(
    r"(?<![a-z])(" + "|".join(map(re.escape, sorted(TERM_LOOKUP, key=len, reverse=True)))
    + r")(?:es|s)?(?![a-z])", re.I)
WOODWORK = re.compile(r"\b(?:woodworking|carpentry|plywood|milling|wood(?:en)? (?:panel|board|piece|plank)s?)\b", re.I)
COMPUTING = re.compile(r"\b(?:networks?|routers?|LLMs?|models?|packets?|inference|training|datasets?|classification|neural)\b", re.I)
DECLARED = re.compile(
    r"\b(?i:model|algorithm|framework|dataset|software|package|tool|method|system)\s+"
    r"(?i:called|named|dubbed)\s+[“\"']?([A-Z][A-Za-z0-9-]{2,40})\b")
IDENTITY = re.compile(
    r"(?<![A-Za-z0-9_])(?:[A-Za-z]+[a-z][A-Z][a-zA-Z0-9]*|[A-Z]{2,}[0-9]+[A-Za-z0-9]*"
    r"|(?:GPT|Claude|Llama|Qwen|Gemini)[- ]\d+(?:\.\d+)*[a-z]?|scikit-learn)"
    r"(?![A-Za-z0-9_])")
MODEL_CONTEXT = re.compile(r"\b(?:Claude|Anthropic|LLMs?|tokens?|language models?|inference|API)\b", re.I)
LITERATURE = re.compile(r"\b(?:poems?|poetry|poets?|syllables?|verse|stanzas?|sonnets?|literature|composer|musical)\b", re.I)
MODEL_NAMES = re.compile(r"\b(?:Haiku|Opus|Sonnet)\b")


# Keep location attached to the event in simple active sentences. Use only
# fully recognized technical nouns. Qualifiers, negation and clauses go to the model.
LOCATED_EVENT = re.compile(
    r"(?:the )?([a-z -]{2,65}?) (generate[sd]?|produce[sd]?|induce[sd]?|trigger(?:s|ed)?) "
    r"(?:the )?([a-z -]{2,65}?) (above|below|near) (?:the )?([a-z -]{2,65})\.", re.I)


def located_event(body, hints):
    event = LOCATED_EVENT.fullmatch(body)
    if not event:
        return None
    nouns = []
    for index in (1, 3, 5):
        match = TERM_PATTERN.fullmatch(event[index])
        if not match or match[1].casefold() not in hints:
            return None
        nouns.append(hints[match[1].casefold()])
    subject, obj, place = nouns
    location = {"above": "上方", "below": "下方", "near": "附近"}[event[4].lower()]
    verb = "产生" if event[2].lower().startswith(("generat", "produc")) else "引发"
    tense = "了" if event[2].lower().endswith("ed") else ""
    return f"{subject}在{place}{location}{verb}{tense}{obj}。"


def term_hints(body, context):
    choices = {}
    for match in TERM_PATTERN.finditer(body):
        term = match[1].casefold()
        target = TERM_LOOKUP[term]
        if term in ("router", "routing") and WOODWORK.search(body):
            target = "木工铣机" if term == "router" else "铣削"
        elif term in ("router", "routing", "ground truth", "generalization", "regularization"):
            if not COMPUTING.search(context):
                continue
        choices[term] = target
    return choices


def proper_names(body, context, declared):
    names = set(IDENTITY.findall(body))
    names.update(DECLARED.findall(body))
    names.update(word for word in re.findall(r"\b[A-Z][A-Za-z0-9-]{2,40}\b", body)
                 if word in declared)
    if not LITERATURE.search(body) and (MODEL_CONTEXT.search(context) or
            (len(set(MODEL_NAMES.findall(body))) >= 2 and "$" in body)):
        names.update(MODEL_NAMES.findall(body))
    return sorted(names, key=lambda n: (-len(n), n))


def name_pattern(names):
    return re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(map(re.escape, names))
                      + r")(?![A-Za-z0-9_])")



MARKERS = re.compile(r"</?b\d+>|\{\{?v?\d+\}?\}|\[\d+(?:\s*[,–-]\s*\d+)*\]")
BROKEN_MARKUP = re.compile(
    r"</|<\s*b\d+\b|(?<![\w/])/b\d+\b|【原文(?:开始|结束)】"
    r"|文档题目仅供参考|术语参考|译文正文|只输出译文|不要额外解释|仅供判断含义"
)
NUMBER = re.compile(r"(?<![A-Za-z0-9])[-−+]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*[%％]|[kKMB](?![A-Za-z0-9]))?")
SI_UNIT = r"(?:ppm|ppb|ppt|°\s*[CF]|%|％|[µμncmkMG]?(?:m|g|L|s|Pa|Hz|mol|J|W|V|A|N|eV)|dB|K)"
MEASUREMENT_ONLY = re.compile(rf"^(?:\s*[+−-]?\d+(?:,\d{{3}})*(?:\.\d+)?\s*{SI_UNIT}\s*)+$")
FIXED_LABELS = {"enabled":"已启用", "disabled":"已禁用", "true":"真", "false":"假", "temperature":"温度", "humidity":"湿度", "mean":"均值", "median":"中位数", "standard deviation":"标准差", "sample size":"样本量", "yes": "是", "no": "否", "keep closed": "保持关闭", "keep open": "保持开启"}
ACOUSTIC_CONTEXT = re.compile(r"\b(?:audio|sound|sounds|acoustic|recording|recordings)\b")
PHYSICAL_CONTROL = re.compile(r"\b(?:roof|door|window|valve|lid|hatch|shutter|gate)\b", re.I)
HEADING = re.compile(r"(?P<left>(?:<b\d+>)*)(?P<number>(?:\d+(?:\.\d+)*\.?\s+)?)(?P<label>[A-Za-z ]+)(?P<right>(?:</b\d+>)*)")
RUN_IN_HEADINGS = ("abstract", "introduction", "background", "methods", "results",
                   "discussion", "conclusion", "conclusions", "keywords")
RUN_IN_LABELS = {**HEADINGS, "summary":"总结","materials and methods":"材料与方法","data availability":"数据可用性","supplementary material":"补充材料","findings":"研究发现","objectives":"研究目标","acknowledgements":"致谢","references":"参考文献","appendix":"附录", "methods": "方法", "keywords": "关键词"}
COMPACT_HEADINGS = {word.replace(" ", ""): label for word, label in RUN_IN_LABELS.items()}
INLINE_HEADING = re.compile(
    r"(?P<left>(?:<b\d+>)*)\s*(?P<label>"
    + "|".join(r"\s*".join(word) for word in RUN_IN_HEADINGS)
    + r")\s*[.:](?=\s|<|$)(?P<right>(?:\s*</b\d+>)*)\s*", re.I
)
EXACT_TERMS = {"oceanography": "海洋学", "oceanographer": "海洋学家", "oceanographers": "海洋学家"}
SENTENCE_BREAK = re.compile(r"(?<!\b[A-Za-z]\.)(?<!\bet al\.)(?<!\bFig\.)(?<=[.!?])\s+(?=[A-Z])")


# A numbered caption is independent of its prose. Keep the number out of
# inference, so identical captions can share an exact, document-local result.
CAPTION = re.compile(r"^(Figure|Fig\.|Table|Equation|Eq\.|Appendix|Section|Site|Step|Experiment|Example|Algorithm|Chapter|Panel|Case|Sample|Group)\s+(\d+(?:\.\d+)*[a-zA-Z]?)(?:[.:]\s+|\s+[–—]\s+)(?=[A-Z])", re.I)
CAPTION_ZH = dict(zip("figure fig. table equation eq. appendix section site step experiment example algorithm chapter panel case sample group".split(),
                       "图 图 表 公式 公式 附录 节 站点 步骤 实验 示例 算法 章 分图 案例 样本 组".split()))
ENGLISH_RUN = re.compile(r"(?<![A-Za-z])(?:[A-Za-z]{2,}[\s,;:–—-]+){5,}[A-Za-z]{2,}\b")
RELATION = re.compile(r"(?:<=|>=|[<>=≤≥])\s*[+−-]?\d+(?:\.\d+)?")
UNIT_PAIR = re.compile(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?)\s*(°\s*[CF]|ppm|ppb|[kMG]?Hz|[munμµ]?mol|[munμµ]?g|kg|[cmk]?m|mL|[kM]?Pa)(?![a-zA-Z])")
def consistent(source, value):
    def relations(x):
        x=x.replace("−","-").replace("<=","≤").replace(">=","≥")
        return Counter(re.sub(r"\s+","",v) for v in RELATION.findall(MARKERS.sub("",x)))
    def units(x):
        for word,unit in (("摄氏度","°C"),("毫米","mm"),("厘米","cm"),("千米","km"),("千克","kg"),("毫克","mg"),("毫升","mL"),("千帕","kPa"),("赫兹","Hz"),("克","g"),("米","m")):
            x=re.sub(r"(?<=\d)\s*"+word,unit,x)
        return Counter((n,re.sub(r"\s+","",u).replace("µ","μ")) for n,u in UNIT_PAIR.findall(x))
    if not same_measurements(source,value) or relations(source)!=relations(value):
        return False
    if UNIT_PAIR.search(source) and units(source)-units(value):
        return False
    if re.search(r"\b(?:did|do|does|was|were|is|are|can|could|would|should|will|has|have)\s+not\b(?!\s+only)|\b(?:never|cannot|no significant|no evidence)\b",source,re.I):
        if not re.search(r"[无未没不非否难]|缺乏",value):
            return False
    return True

def suspect(source, value):
    # Reject conspicuously truncated translations and leftover English prose.
    words = re.findall(r"\b[a-z]{2,}\b", source)
    if len(words) < 4:
        return False
    if len(words) >= 16 and len(re.findall(r"[\u3400-\u9fff]",value)) < len(words)//3:
        return True
    return any(len(re.findall(r"\b[a-z]{2,}\b",m[0])) >= 4 and m[0] in source
               for m in ENGLISH_RUN.finditer(value))

def looks_like_citation(text):
    # Exclude individual bibliographic blocks only. Mixed pages still need review.
    if not re.match(r"^(?:(?:\[\d+\]|\d+[.)])\s*)?[A-Z][\w’'-]+,?\s+(?:[A-Z]\.|[A-Z]{1,3}\b)", text):
        return False
    year = re.search(r"\b(?:19|20)\d{2}[a-z]?\b", text)
    locator = re.search(r"\b10\.\d{4,9}/\S+|\b\d+\s*[-–]\s*\d+\b|\barXiv:\s*\d{4}\.\d+", text, re.I)
    return bool(year and locator)


def review_pages(path):
    import pymupdf
    pages=[]
    with pymupdf.open(path) as pdf:
        for page in pdf:
            # Report candidates, never erase figures, references or embedded code.
            for block in page.get_text("blocks"):
                if block[6] != 0:
                    continue
                line = " ".join(block[4].replace("-\n","").split())
                if looks_like_citation(line):
                    continue
                if any(len(re.findall(r"\b[a-z]{2,}\b",m[0])) >= 5
                       for m in ENGLISH_RUN.finditer(line)):
                    pages.append(page.number+1)
                    break
    return pages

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


def worker_count():
    if (os.cpu_count() or 1) < 6:
        return 1
    import ctypes
    # MEMORYSTATUSEX starts with two DWORDs followed by seven DWORDLONGs.
    memory = (ctypes.c_uint64 * 8)()
    memory[0] = ctypes.sizeof(memory)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        return 1
    available = memory[2] / (1024 ** 3)
    if available >= 6:
        return 3
    return 2 if available >= 3 else 1


PDF_TAG = re.compile(r"</?b\d+>")
EDGE_TAG = re.compile(r"^(?:<b\d+>\s*)+")
TOKEN = re.compile(r"[A-Za-z0-9]+(?:,[A-Za-z]+)*")


def pdf_spaces(document):
    # Recover word boundaries only when supported by the original text layer.
    splits = {}
    words = set()
    for page in document:
        for line in page.get_text().splitlines():
            parts = list(TOKEN.finditer(line))
            words.update(m[0] for m in parts)
            for start, first in enumerate(parts):
                previous = first
                joined = first[0]
                for following in parts[start+1:start+3]:
                    gap = line[previous.end():following.start()]
                    if not gap.isspace() and gap != ", ":
                        break
                    joined += gap.strip() + following[0]
                    previous = following
                    if len(joined) < 6:
                        continue
                    spaced = " ".join(line[first.start():following.end()].split())
                    if splits.setdefault(joined, spaced) != spaced:
                        splits[joined] = joined
        if len(splits) > 150000:
            break
    return {key: value for key, value in splits.items() if key not in words and key != value}


def pdf_translate(engine, text):
    original = text
    text = TOKEN.sub(lambda m: engine.spaces.get(m[0], m[0]), text)
    # An unmatched leading marker is a list glyph or an initial formula.
    # Keep it out of the model. Paired style spans still surround their text.
    edge = EDGE_TAG.match(text)
    lead = ""
    if edge and not any("</" + tag[1:] in text for tag in PDF_TAG.findall(edge[0])):
        lead, text = edge[0], text[edge.end():]
    if not text.strip():
        return original
    result = engine.translate(text)
    tags = PDF_TAG.findall(text)
    if not tags:
        return original if result == text else lead + result
    # Formula IDs identify their source objects even when Chinese syntax
    # changes word order. Paired style tags must stay properly nested.
    def intact(value):
        found = PDF_TAG.findall(value)
        return found == tags or (not any(t.startswith("</") for t in tags)
                                 and Counter(found) == Counter(tags))

    if result != text and intact(result):
        return lead + result
    # A single styled span covering the full text is safe to strip and
    # restore. Embedded styles cannot be reassigned to arbitrary Chinese words.
    wrapper = re.fullmatch(r"(<b(\d+)>)([^<>]+)(</b\2>)", text)
    if wrapper and len(wrapper[3].split()) >= 2:
        inner = engine.translate(wrapper[3])
        if inner != wrapper[3] and not PDF_TAG.search(inner) and consistent(wrapper[3],inner):
            return lead + wrapper[1] + inner + wrapper[4]
    # Formula placeholders look like HTML to a language model. Retry with
    # unambiguous identifiers, then restore the original tokens in order.
    if "ZQVAR" not in text and not any(tag.startswith("</") for tag in tags):
        aliases = [f"ZQVAR{i}Z" for i in range(len(tags))]
        iterator = iter(aliases)
        masked = PDF_TAG.sub(lambda _: " " + next(iterator) + " ", text)
        retry = engine.translate(masked, context="ZQVAR 编号表示数学变量，须按顺序逐字保留")
        if (retry != masked and Counter(re.findall(r"ZQVAR\d+Z", retry)) == Counter(aliases)
                and not PDF_TAG.search(retry)):
            for alias, tag in zip(aliases, tags):
                retry = retry.replace(alias, tag)
            if ("ZQVAR" not in retry and measurements(retry) == measurements(text)
                    and Counter(MARKERS.findall(retry)) == Counter(MARKERS.findall(text))):
                return lead + retry
    # Isolate a failed formula sentence so other complete sentences can translate.
    parts = SENTENCE_BREAK.split(text)
    if 1 < len(parts) <= 12 and all(
            Counter(re.findall(r"<b(\d+)>",part)) >= Counter(re.findall(r"</b(\d+)>",part)) for part in parts
    ) and not any("</" + tag[1:] in text and "</" + tag[1:] not in part
                  for part in parts for tag in PDF_TAG.findall(part) if not tag.startswith("</")):
        fragments = []
        for part in parts:
            value = engine.translate(part)
            fragments.append(value if Counter(PDF_TAG.findall(value)) == Counter(PDF_TAG.findall(part)) else part)
        if fragments != parts and consistent(text, " ".join(fragments)):
            return lead + " ".join(fragments)
    return original



class Inference:
    def __init__(self, port, key):
        self.address = f"http://127.0.0.1:{port}"
        self.key = key
        self.client = build_opener(ProxyHandler({}))
        self.document_context = ""
        self.declared = frozenset()
        self.pending = {}
        self.lock = Lock()

    def learn_names(self, blocks):
        # Called before the worker pool starts, never during inference.
        names = set(self.declared)
        for block in blocks:
            names.update(DECLARED.findall(block))
            if len(names) >= 512:
                break
        self.declared = frozenset(names)

    def call(self, route, payload=None, timeout=10):
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = Request(self.address + route, data=data, headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {self.key}",
        })
        with self.client.open(request, timeout=timeout) as response:
            return json.load(response)

    def translate(self, text, *, label_unit=False, context="", preceding=None):
        # Share identical requests only within the lifetime of this document.
        key = (text, label_unit, context, preceding, self.document_context, self.declared)
        with self.lock:
            future = self.pending.get(key)
            if future is None:
                future = self.pending[key] = Future()
                owner = True
            else:
                owner = False
        if not owner:
            return future.result()
        try:
            value = self._translate(text, label_unit, context, preceding)
        except BaseException as exc:
            future.set_exception(exc)
            with self.lock:
                self.pending.pop(key, None)
            raise
        future.set_result(value)
        return value

    def _translate(self, text, label_unit, context, preceding):
        plain = text.strip()
        caption = CAPTION.match(plain) if not label_unit and preceding is None else None
        if caption:
            rest = plain[caption.end():]
            result = self.translate(rest, context=context)
            if result != rest:
                kind=CAPTION_ZH[caption[1].lower()]
                head = ("第" + caption[2] + kind if kind in ("章","节") else kind + " " + caption[2])
                return head + "：" + result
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
        scope = " ".join((body, context, preceding or "", self.document_context))
        hints = term_hints(body, scope)
        names = proper_names(body, scope, self.declared)
        if names:
            match_name = name_pattern(names)
            expected = Counter(match_name.findall(body))
            if match_name.fullmatch(body.strip()):
                return text
        if lowered.strip() in hints and not names and not MARKERS.search(body):
            return prefix + hints[lowered.strip()]
        terms = [f"{source} 翻译成 {target}" for source, target in hints.items()]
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
        if not names:
            event = located_event(body, hints)
            if event:
                return prefix + event
        if names:
            notes.append("以下专有名称保留原文拼写和大小写：" + "、".join(names))
        if glossary:
            notes.append(f"术语参考：\n{glossary}")
        if PDF_TAG.search(body) and "</b" not in body:
            notes.append("每个 <b数字> 代表一个数学符号。保留标记，在中文中紧跟它所指的名词，勿在前后重复介词。")
        if re.search(r"\bcosts?\b",lowered) and re.search(r"\d(?:x|×|-fold)\b",lowered) and re.search(r"sav|reduc|decreas",lowered):
            notes.append("若原文表示成本降低的倍数，保留原来的数字，写为成本节约倍数达N倍，不可写减少了N倍。")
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
                guidance += "请完整翻译每句话，不省略任何分句。保留数值、单位缩写、不等号及正负号。\n"
                if protected:
                    guidance += "逐字保留下列占位符：" + json.dumps(protected, ensure_ascii=False) + "\n"
            prompt_body = (re.sub(r"(?<=[a-zA-Z])(?=<b\d+>)|(?<=\>)(?=[a-zA-Z])", " ", body)
                           if PDF_TAG.search(body) and "</b" not in body else body)
            aliases = {}
            if attempt and names and "ZXNAME" not in scope:
                aliases = {name: f"ZXNAME{i}Z" for i, name in enumerate(names)}
                prompt_body = match_name.sub(lambda m: aliases[m[0]], body)
                guidance += "专名已编码，逐字保留所有 ZXNAME 编码。\n"
            request = instruction + "\n" + guidance + ("待译原文：\n" if guidance else "") + prompt_body
            response = self.call("/v1/chat/completions", {
                "messages": [{"role": "user", "content": request}],
                "temperature": 0 if attempt == 0 else 0.25,
                "max_tokens": max_tokens,
            }, timeout=240)
            choice = response["choices"][0]
            value = choice["message"]["content"].strip()
            for name, alias in aliases.items():
                value = value.replace(alias, name)
            if aliases and "ZXNAME" in value:
                continue
            if names and Counter(match_name.findall(value)) != expected:
                continue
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
                    and consistent(body, value) and not suspect(body, value)):
                return prefix + value
        # One bounded recovery pass. A malformed sentence must not cancel
        # adjacent sentences. Never split a style span across boundaries.
        if preceding is None and not label_unit and "</b" not in body and not PDF_TAG.search(body):
            parts = SENTENCE_BREAK.split(body)
            if 1 < len(parts) <= 12:
                fixed = []
                for i,part in enumerate(parts):
                    piece = self.translate(part, context=context, preceding=parts[i-1][-160:] if i else "")
                    fixed.append(piece)
                joined = " ".join(fixed)
                if (fixed != parts and consistent(body, joined)
                        and Counter(MARKERS.findall(joined)) == Counter(protected)):
                    return prefix + joined
        return text


def same_measurements(source, translated):
    # Permit exact conversions like 80k -> 8万 only when the English source
    # actually uses a lowercase thousands suffix. Uppercase K can mean kelvin.
    scale = r"(?<![A-Za-z0-9.,])(\d+(?:\.\d+)?)"
    if re.search(scale + r"k\b", source) and re.search(scale + r"\s*万", translated):
        def expand(match):
            return format((Decimal(match[1]) * (1000 if match[0].endswith("k") else 10000)).normalize(), "f")
        source = re.sub(scale + r"k\b", expand, source)
        translated = re.sub(scale + r"\s*万", expand, translated)
    return measurements(source) == measurements(translated)


def measurements(text):
    clean = MARKERS.sub("", text)
    return Counter(re.sub(r"[\s,]", "", value).replace("％", "%").replace("−", "-").casefold()
                   for value in NUMBER.findall(clean))


@contextmanager
def local_inference(root, model, folder):
    workers = worker_count()
    with ExitStack() as stack:
        try:
            engine = stack.enter_context(start_server(root, model, folder, workers))
        except PaperError:
            if workers == 1:
                raise
            engine = stack.enter_context(start_server(root, model, folder, 1))
        yield engine


@contextmanager
def start_server(root, model, folder, workers):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    key = secrets.token_hex(24)
    executable = engine_binary(root)
    args = [str(executable), "--model", str(model), "--host", "127.0.0.1", "--port", str(port),
            "--api-key", key, "--threads", str(min(8, os.cpu_count() or 4)),
            "--ctx-size", str(8192 * workers), "--parallel", str(workers), "--no-webui", "--no-warmup"]
    with (folder / "inference.log").open("wb") as log:
        process = subprocess.Popen(args, cwd=executable.parent, creationflags=subprocess.CREATE_NO_WINDOW,
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        close_job = None
        try:
            close_job = bind_process_lifetime(process)
            inference = Inference(port, key)
            inference.workers = workers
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


async def translate_layout(source, output, status, translator, *, semantic=False, workers=1, engine=None):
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
            result = pdf_translate(engine, text) if engine else translator(text)
            with report_lock:
                self.record(text, result)
                progress(status, stage=f"正在翻译正文 · 已处理 {self.completed} 个文本块", percent=last_percent)
            return result

        completed = 0

        def record(self, text, result):
            self.completed += 1
            if re.search(r"[\u3400-\u9fff]", result) and result != text:
                self.translated += 1
                if re.search(r"(?:\b[A-Za-z]+\s+){7}[A-Za-z]+", result):
                    self.retained += 1
            elif len(re.findall(r"\b[A-Za-z]+\b", text)) >= 8:
                self.retained += 1

    report_lock = Lock()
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
                source, Path(working), Path(os.environ["PAPER_ZH_LAYOUT_CACHE"]) / "fonts", translator,
                workers=workers, report=lambda page, total: progress(status, stage=f"正在整理标题和表格 · 第 {page} / {total} 页")
            )
        config = TranslationConfig(
            translator=adapter, input_file=layout_source, lang_in="en", lang_out="zh-CN",
            doc_layout_model=OnnxModel.from_pretrained(), output_dir=working, no_dual=True,
            min_text_length=2,
            use_rich_pbar=False, qps=12, pool_max_workers=workers, auto_extract_glossary=False,
            watermark_output_mode=WatermarkOutputMode.NoWatermark, report_interval=0.35,
        )
        last_percent = 0
        async for event in async_translate(config):
            kind = event["type"]
            if kind.startswith("progress") and "overall_progress" in event:
                percent = min(99, round(event["overall_progress"]))
                with report_lock:
                    if percent > last_percent:
                        last_percent = percent
                        stage = (f"正在处理版面 · 已处理 {adapter.completed} 个文本块"
                                 if adapter.completed else "正在分析分栏、图表和公式…")
                        progress(status, stage=stage, percent=percent)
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
                progress(status, stage="正在检查译文中的连续英文…", percent=99)
                pages = review_pages(output)
                progress(status, stage="原版式译文已生成", percent=100, retained=adapter.retained,
                         reviewPages=pages, blocks=adapter.completed)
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
            translate_document(source, output, status, engine.translate, workers=engine.workers, learn=engine.learn_names)
        return

    import pymupdf

    progress(status, stage="正在读取 PDF…")
    with pymupdf.open(source) as pdf:
        if pdf.needs_pass:
            raise PaperError("请先解锁加密 PDF，再生成原版式译文。")
        if not any(re.search(r"[A-Za-z]{3}", p.get_text()) for p in pdf):
            raise PaperError("PDF 没有可用的英文文字层，请先进行 OCR。")
        spaces = pdf_spaces(pdf)
        declared = {name for page in pdf for name in DECLARED.findall(page.get_text())}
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
    # Load heavy layout imports while the separate model process starts.
    def preload():
        from babeldoc.format.pdf.high_level import async_translate
    with ThreadPoolExecutor(max_workers=1) as loader, ExitStack() as resources_stack:
        imports = loader.submit(preload)
        engine = resources_stack.enter_context(local_inference(root, model, status.parent))
        imports.result()
        engine.spaces = spaces
        engine.declared = frozenset(sorted(declared)[:512])
        engine.document_context = title
        asyncio.run(translate_layout(source, output, status, engine.translate, semantic=True, workers=engine.workers, engine=engine))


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
