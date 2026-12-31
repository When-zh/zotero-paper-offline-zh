"""Layout-preserving Chinese–English PDF translation worker."""

import asyncio
from decimal import Decimal
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Lock, BoundedSemaphore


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
from translate import HEADINGS, Block, LocalTranslator, PaperError, progress as write_progress
from assistance import Assistance


# Each worker process owns one document. Do not persist candidate terms or text.
network = None


def progress(path, **state):
    if network and network.status():
        state["network"] = network.status()
    write_progress(path, **state)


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
    "transit depth": "凌星深度",
    "transit light curve": "凌星光变曲线",
    "host star": "宿主恒星",
    "exoplanet": "系外行星",
    "limit of detection": "检出限",
    "detection limit": "检出限",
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
TERMS.update({
    "south china sea": "南海", "luzon strait": "吕宋海峡", "kuroshio": "黑潮",
    "kuroshio current": "黑潮", "barotropic tide": "正压潮", "baroclinic tide": "斜压潮",
    "energy flux": "能量通量", "isopycnal": "等密度面",
    "thermocline": "温跃层", "semidiurnal tide": "半日潮",
    "diurnal tide": "全日潮", "pycnocline": "密跃层", "tidal conversion": "潮汐能转换",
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


MARINE = re.compile(r"\b(?:ocean\w*|seawater|sea|internal waves?|internal tides?|marine|salinity|thermocline|seafloor|moored|isopycnal)\b",re.I)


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
    if COMPUTING.search(context) and re.search(r"\brecall\b",context,re.I):
        for term,target in (("recall","召回率"),("precision","精确率")):
            if re.search(r"\b"+term+r"\b",body,re.I):
                choices[term]=target
    if MARINE.search(context):
        for term, target in (("internal gravity wave","内重力波"),("semidiurnal","半日"),("semi-diurnal","半日"),
                             ("diurnal","全日"),("semidiurnal beam","半日潮波束"),("diurnal energy flux","全日潮能量通量"),("resonant cavity","共振腔"),("lee wave","背风波"),
                             ("field data","现场观测数据"),("subsurface","海面以下"),
                             ("shoaling","浅化"), ("overturning circulation","翻转环流"),
                             ("mooring","锚系"), ("water column","水柱"), ("wave breaking","波浪破碎")):
            if re.search(r"\b"+term+r"s?\b",body,re.I):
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
NO_EVIDENCE = re.compile(r"\b(?:found no|did not find|no evidence of|no evidence that)\b", re.I)


# Only enforce unambiguous cues. Multiple trends in one sentence can be
# reordered, so check explicit endpoints independently of clause order.
TREND_UP = re.compile(r"\b(?:increased|rose|grew|higher|overestimated?)\b|上升|升高|增加|增长|高于|高估", re.I)
TREND_DOWN = re.compile(r"\b(?:decreased|fell|declined|dropped|lower|underestimated?)\b|下降|降低|减少|低于|低估", re.I)
ENDPOINTS = re.compile(r"(?:\bfrom\s+|从|由)\s*([+−-]?\d+(?:\.\d+)?)(?:\s*(?:[%％]|°\s*C|摄氏度|[a-zA-Zμ]+))?\s*(?:\bto\s+|(?:上升|下降|增加|减少|升高|降低|增|升|降)?[至到])\s*([+−-]?\d+(?:\.\d+)?)", re.I)
NEGATIVE = re.compile(r"\b(?:not(?! only\b)|never|cannot|neither|without|failed to|no (?:evidence|significant|effect|difference|association|correlation|increase|decrease))\b|n['’]t\b|未能|未发现|未观察|未见|没有|无法|不能|并不|无显著|无统计|不存在|不显著|不支持|并非|而非", re.I)
LIMITS = (
    (r"at least|no less than|not less than|不少于|不低于|至少(?:有|为|需要|(?:持续|维持|保持|早|晚|多|少)了?|比[^，。；\d]{1,12}(?:早|晚|多|少)了?)?|大于等于|≥", "min"),
    (r"at most|no more than|not more than|not exceeding|(?:does |did |do )?not exceed|最多(?:有|为)?|不大于|不超过|至多|不高于|小于等于|≤", "max"),
    (r"less than|below|小于|低于|不足|<", "lt"),
    (r"more than|greater than|above|超过|大于|高于|>", "gt"),
)
LIMIT = re.compile("("+ "|".join(x for x,_ in LIMITS) +r")\s*([+−-]?\d+(?:\.\d+)?)",re.I)


def bounds(text):
    text = MARKERS.sub("",text).replace("−","-").replace("<=","≤").replace(">=","≥")
    text = re.sub(r"(?:没有|未曾|未)超过", "不超过", text)
    return {(next(kind for expr,kind in LIMITS if re.fullmatch(expr,word,re.I)),number)
            for word,number in LIMIT.findall(text)}


def meaning_preserved(source, value):
    if not (HAN.search(source) or HAN.search(value)):
        return True
    if (re.search(r"\b(?:responses|questionnaires)\b",source,re.I)
            and re.search(r"有效(?:的)?(?:问卷|答卷|回复)",value)
            and not re.search(r"\b(?:valid|usable|eligible|qualified|complete|accepted)\b",source,re.I)):
        return False
    # Adding negation to a significant result can invert the conclusion.
    significance = r"\b(?:statistically significant|significant difference)\b|具有统计学意义|差异显著|显著差异"
    null_result = r"\b(?:not (?:statistically )?significant|no (?:statistically )?significant|statistically insignificant|nonsignificant)\b|无统计学意义|不具(?:有)?统计学意义|无显著|没有显著|不显著"
    if re.search(significance,source,re.I) and not re.search(null_result,source,re.I) and re.search(null_result,value,re.I):
        return False
    equivalent_negative = (
        (re.search("不能确定|无法确定|尚不确定",source) and re.search(r"\b(?:uncertain|unclear|undetermined)\b",value,re.I))
        or (re.search("未能|无法",source) and re.search(r"\bfailure to\b",value,re.I)))
    if NEGATIVE.search(source) and not (equivalent_negative or NEGATIVE.search(value) or re.search(
            r"不(?!仅)|无|非|未|没|缺乏|否定|难以|\b(?:no|rather than|instead of|lack\w*|unable|insignificant|nonsignificant|unlikely)\b|≤|≥",value,re.I)):
        return False
    if re.search("不太可能|不大可能",source) and not re.search(r"\b(?:unlikely|improbable|not likely|little chance|low probability)\b",value,re.I):
        return False
    if re.search(r"\bfalse (?:positives|negatives)\b",source,re.I) and not re.search(r"\brates?\b",source,re.I) and re.search("假[阴阳]性率|误报率|漏报率",value):
        return False
    if "凌星深度" in source and not re.search(r"\btransit depths?\b",value,re.I):
        return False
    if "浓度" in source and ("检出限" in source or "检测限" in source):
        if not re.search(r"\bconcentrations?\b",value,re.I) or not re.search(
                r"\b(?:detection limits?|limits? of detection|LOD)\b",value,re.I):
            return False
        if re.search(r"浓度(?:低于|小于)",source) and re.match(r"^(?:the )?detection limit",value,re.I):
            return False
    if ENDPOINTS.search(source):
        a = ENDPOINTS.findall(source.replace("−","-"))
        b = ENDPOINTS.findall(value.replace("−","-"))
        if any((y,x) in b and (y,x) not in a for x,y in a):
            return False
    if LIMIT.search(source):
        original, candidate = bounds(source), bounds(value)
        for kind,number in original:
            if kind not in ("min","max") or (kind,number) in candidate:
                continue
            suffix = "以上" if kind == "min" else "以下"
            if not re.search(r"(?<!\d)"+re.escape(number)+r"\s*[%％一-鿿a-zA-Z]{0,6}"+suffix,value):
                return False
        if any(n==m and (other,n) not in original and (kind,n) not in candidate
               for kind,n in original for other,m in candidate):
            return False
    def trend(t):
        t = re.sub(r"(?:未曾|没有|未|不)(?:提高|提升|上升|增加|降低|下降|减少)", "", t)
        up = TREND_UP.search(t) or re.search(r"提高|提升|上涨", t)
        down = TREND_DOWN.search(t) or re.search(r"\breduced\b|下跌|减小", t, re.I)
        return int(bool(up)) - int(bool(down))
    # Verify the amount associated with each direction even in a mixed sentence.
    def changes(t):
        result=set()
        for m in re.finditer(r"(increased|rose|decreased|fell|reduced)\s+by\s+([0-9.]+)\s*(?:%|percent\b)|"
                             r"(增加|上升|提高|提升|上涨|下降|减少|降低|下跌)了?\s*([0-9.]+)\s*[%％]",t,re.I):
            verb=(m[1] or m[3]).lower()
            result.add((m[2] or m[4],verb in ("increased","rose","增加","上升","提高","提升","上涨")))
        return result
    before,after=changes(source),changes(value)
    if any((n,not up) in after and (n,up) not in after for n,up in before):
        return False
    if trend(source)*trend(value) < 0:
        return False
    if re.search(r"\b(?:statistically significant|significantly)\b|显著|统计学意义", source,re.I) and not re.search(
            r"显著|统计(?:学)?意义|\b(?:significan\w*|nonsignificant|insignificant)\b",value,re.I):
        if re.search(r"\bstatistically\b|统计学|[pP]\s*[<=>]",source,re.I):
            return False
    if re.search(r"\b(?:may|might|possibly|potentially)\b|可能",source,re.I) and not re.search(
            r"可能|或许|有望|也许|或可|潜在|或会|或将|\b(?:may|might|can|could|likely|unlikely|perhaps|possib(?:le|ly|ilit(?:y|ies))|potential\w*)\b",value,re.I):
        if not re.search(r"\bMay\s+\d|\d+\s+May\b",source):
            return False
    if re.search(r"\b(?:associated with|correlated with)\b|与[^。]{1,35}(?:相关|有关)",source,re.I):
        causal = r"\b(?:causes?|caused|leads? to|results? in)\b|导致|引起|造成"
        if re.search(causal,value,re.I) and not re.search(causal,source,re.I):
            return False
    return True


def consistent(source, value):
    def relations(x):
        x=x.replace("−","-").replace("<=","≤").replace(">=","≥")
        return Counter(re.sub(r"\s+","",v) for v in RELATION.findall(MARKERS.sub("",x)))
    def units(x):
        for word,unit in (("摄氏度","°C"),("微克","μg"),("微米","μm"),("毫秒","ms"),("纳米","nm"),("毫米","mm"),("厘米","cm"),("千米","km"),("公里","km"),("千克","kg"),("毫克","mg"),("毫升","mL"),("千帕","kPa"),("赫兹","Hz"),("克","g"),("米","m")):
            x=re.sub(r"(?<=\d)\s*"+word,unit,x)
        for word,unit in (("kilomet(?:er|re)s?","km"),("hertz","Hz"),("milligrams?","mg"),("kilograms?","kg"),("grams?","g"),("millimet(?:er|re)s?","mm"),("centimet(?:er|re)s?","cm"),("met(?:er|re)s?","m"),("degrees? Celsius","°C"),("millilit(?:er|re)s?","mL")):
            x=re.sub(r"(?<=\d)\s*"+word+r"\b",unit,x,flags=re.I)
        return Counter((n,re.sub(r"\s+","",u).replace("µ","μ")) for n,u in UNIT_PAIR.findall(x))
    if "≈" in source and source.count("≈") > len(re.findall(r"≈|约|近似|大概|大致|approximately|about",value,re.I)):
        return False
    if source.count("±") != value.count("±") or not meaning_preserved(source, value):
        return False
    if not same_measurements(source,value) or relations(source)!=relations(value):
        return False
    if NO_EVIDENCE.search(source) and re.search(
            r"(?<!未)(?<!没)(?<!没有)(?:发现|证实|证明|表明)[^。！？；]{0,55}不存在", value):
        return False
    if units(source)-units(value):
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

def bibliography_block(text):
    """Preserve unambiguous runs of multiple references grouped by the PDF parser."""
    if len(text) < 360:
        return False
    # Numbered journal entries with publication years at the end.
    if (re.match(r"^\s*(?:<b\d+>\s*)*\d+\.\s*[A-Z][\w’-]+,", text)
            and len(re.findall(r"\(\s*(?:19|20)\d{2}[a-z]?\s*\)", text)) >= 3
            and len(re.findall(r"\d+\s*[-–]\s*\d+", text)) >= 2
            and len(re.findall(r"\b\d+\.\s*[A-Z][\w’-]+,", text)) >= 3
            and re.search(r"\((?:19|20)\d{2}[a-z]?\)\.?\s*$", text)):
        return True
    first = re.sub(r"^(?:(?:<b\d+>|\[\d+\]|\d+[.)])\s*)+", "", text.strip())
    if not re.match(r"[A-ZÀ-Þ][\w’'.-]+(?:,?\s+[A-ZÀ-Þ][\w’'.-]*){1,5},?", first):
        return False
    years = list(re.finditer(r"\.\s+(?:19|20)\d{2}[a-z]?\.", text))
    if len(years) < 3 or years[0].start() > 320:
        return False
    locations = re.findall(r"\bIn\s+[A-Z]|\b\d+\s*[-–]\s*\d+\b|doi.org/|arXiv:|\bCoRR\b", text)
    return len(locations) >= 2 and len(text) < 430 * len(years)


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


def pdf_symbol_map(document):
    # Some Type 1 subsets store ± and ° as 6 and u. Require a matching
    # symbol font and exact neighbouring digits from the PDF text layer.
    fixes = {}
    for page in document:
        if not any(f[3].split("+")[-1] in ("AdvP414BFB","AdvP44E6F4","AdvP7DA6","AdvP7DB7") for f in page.get_fonts()):
            continue
        import pymupdf
        for block in page.get_text("dict",flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
            for line in block.get("lines",()):
                spans = line["spans"]
                for i,span in enumerate(spans):
                    token = span["text"].strip()
                    font = span["font"]
                    before = spans[i-1]["text"] if i else ""
                    after = spans[i+1]["text"] if i+1 < len(spans) else ""
                    operator = {("AdvP7DA6","."):">", ("AdvP7DA6",","):"<",
                                ("AdvP7DA6","$"):"≥", ("AdvP7DB7",","):"≈"}.get((font,token))
                    if operator:
                        # Bind to the following unit/word too. A comma is used
                        # for both < and ≈ in different subsets of the same PDF.
                        right = re.match(r"\s*(\d+(?:,\d{3})*(?:\.\d+)?(?:%|-(?:[a-zA-Z]+)?| [a-zA-Z]+))",after)
                        if right:
                            fixes[token+right[1]] = operator+right[1]
                    if font == "AdvP414BFB" and token == "6":
                        left = re.search(r"(\d+(?:\.\d+)?)\s*$",before)
                        right = re.match(r"\s*(\d+(?:\.\d+)?%?)",after)
                        if not right:
                            continue
                        number = right[1]
                        if left:
                            fixes[left[1]+" 6 "+number] = left[1]+" ± "+number
                        elif (i+2 < len(spans) and spans[i+2]["font"]=="AdvP44E6F4"
                              and spans[i+2]["text"].strip()=="u"):
                            fixes["6"+number+"u"] = "±"+number+"°"
                        elif number.endswith("%"):
                            fixes["6"+number] = "±"+number
                    if font == "AdvP44E6F4" and token == "u":
                        left = re.search(r"(\d+(?:\.\d+)?)\s*$",before)
                        if left:
                            fixes[left[1]+"u"] = left[1]+"°"
    return fixes


def restore_symbols(text, fixes):
    for source in sorted(fixes, key=len, reverse=True):
        left = r"(?<!\S)|(?<=\()" if source.startswith((".",",","$")) else r"(?<![\d.])"
        text = re.sub("(?:"+left+")"+re.escape(source)+r"(?![\dA-Za-z])", fixes[source], text)
    return text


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


def restore_caption_spacing(text):
    # Only repair an unambiguous reference + number + reporting verb.
    return re.sub(r"\b(Table|Figure|Fig\.|Equation|Eq\.|Section)\s*(\d+(?:\.\d+)*)\s*"
                  r"(shows?|indicates?|demonstrates?|suggests?|illustrates?)\s*that\b",
                  r"\1 \2 \3 that", text, flags=re.I)


def pdf_metadata(text):
    if re.fullmatch(r"(?i)\s*(?:doi:\s*|https?://doi.org/)?10\.\d{4,9}/\S+\s*", text):
        return True
    if re.fullmatch(r"(?i)(?:<b\d+>\s*)?.{0,58}\ball rights reserved\.?", text.strip()):
        return True
    # Dense author bylines separated by superscript affiliation markers.
    names = [part.strip(" ,&") for part in PDF_TAG.split(text) if part.strip(" ,&")]
    return (len(names) >= 6 and not re.search(r"[。!?;:]|\.\s+[A-Z][a-z]+\s+(?:is|are|was)\b", text)
            and sum(bool(re.fullmatch(r"[A-ZÀ-Þ][\w’.'() -]{2,45}", n)) and
                    len(n.split()) <= 6 for n in names) >= len(names) * .85)


class TextProgress:
    """Estimate by source text volume. Never use layout skips as translated work."""
    def __init__(self, source, reverse=False):
        import pymupdf
        self.pattern = HAN if reverse else re.compile(r"[A-Za-z]")
        with pymupdf.open(source) as doc:
            self.total = sum(self.weight(page.get_text()) for page in doc)
        self.done = self.excluded = self.percent = 0

    def weight(self, text):
        return len(self.pattern.findall(PDF_TAG.sub("", text)))

    def update(self, text, skipped=False, credited=0):
        if skipped:
            self.excluded += self.weight(text)
        else:
            self.done += max(0, self.weight(text) - credited)
        estimate = 100 * self.done / max(1, self.total-self.excluded, self.done)
        self.percent = max(self.percent, min(99, round(estimate, 1)))
        return self.percent


def pdf_translate(engine, text, on_sentence=None):
    if pdf_metadata(text):
        return text
    if isinstance(getattr(engine,"symbols",None), dict):
        text = restore_symbols(text, engine.symbols)
    original = text
    text = re.sub(r"\bapertureradar\b","aperture radar",text)
    text = restore_caption_spacing(TOKEN.sub(lambda m: engine.spaces.get(m[0], m[0]), text))
    # An unmatched leading marker is a list glyph or an initial formula.
    # Keep it out of the model. Paired style spans still surround their text.
    edge = EDGE_TAG.match(text)
    lead = ""
    if edge and not any("</" + tag[1:] in text for tag in PDF_TAG.findall(edge[0])):
        lead, text = edge[0], text[edge.end():]
    if not text.strip():
        return original
    tags = PDF_TAG.findall(text)
    # Independently translate complete sentences with standalone formula IDs.
    # A paired styling span may cross a sentence boundary and must stay intact.
    if len(text) >= 350 and tags and "</b" not in text:
        sentences = SENTENCE_BREAK.split(text)
        if 2 <= len(sentences) <= 12:
            pieces = []
            for sentence in sentences:
                piece = pdf_translate(engine, sentence)
                pieces.append(piece)
                if on_sentence:
                    on_sentence(sentence)
            joined = " ".join(pieces)
            # Each sentence has passed checks or fallen back to its original.
            # Do not regenerate an entire paragraph for one retained sentence.
            if (HAN.search(joined) and Counter(MARKERS.findall(joined)) == Counter(MARKERS.findall(text))
                    and consistent(text, joined)):
                return lead + joined
    result = engine.translate(text)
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
            value = pdf_translate(engine, part)
            fragments.append(value if Counter(PDF_TAG.findall(value)) == Counter(PDF_TAG.findall(part)) else part)
        if fragments != parts and consistent(text, " ".join(fragments)):
            return lead + " ".join(fragments)
    return original


HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
ENGLISH = re.compile(r"[A-Za-z]{2,}")


def expand_chinese_scales(text):
    def expand(match):
        factor = 10000 if match[2] == "万" else 100000000
        return format((Decimal(match[1].replace(",", "")) * factor).normalize(), "f")
    return re.sub(r"(?<![A-Za-z0-9.,])([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+(?:\.[0-9]+)?)\s*([万亿])(?![万亿])", expand, text)


def glossary_matches(terms, text, reverse):
    if not terms:
        return {}
    pairs = {zh if reverse else en.casefold():en if reverse else zh for en,zh in terms}
    pattern = "|".join(re.escape(t) for t in sorted(pairs,key=len,reverse=True))
    if not reverse:
        pattern = r"(?<![a-z0-9])(?:" + pattern + r")(?![a-z0-9])"
        text = text.casefold()
    return {m[0]:pairs[m[0]] for m in re.finditer(pattern,text)}


def glossary_ok(matches, value, reverse):
    return all((re.search(r"(?<![A-Za-z0-9])"+re.escape(term)+r"s?(?![A-Za-z0-9])",value,re.I)
                if reverse else term in value) for term in matches.values())


def translation_attempts(engine, text, custom):
    net = getattr(engine,"assistance",None)
    # Only retry a rejected result. Do not send document context, local
    # suggestions, protected aliases or the previous translation.
    if (net and net.cloud and net.review and not custom and 8 <= len(text) <= 2000
            and not re.search(r"ZXNAME|ZXREL|ZQVAR|https?://|\S@\S",text)):
        return (0, 2, 1)
    return (0, 1)


def to_english(engine, text):
    # Keep standalone data-access instructions imperative and URLs verbatim.
    visit = re.fullmatch(r"(\s*)请访问\s*(https?://[A-Za-z0-9._~:/?#@!$&'()*+,;=%-]+)\s*(?:以)?(获取|下载|查看)(数据集|数据|代码|附件|补充材料)[。.]?(\s*)",text)
    if visit:
        action = {"获取":"obtain","下载":"download","查看":"view"}[visit[3]]
        obj = {"数据集":"dataset","数据":"data","代码":"code","附件":"attachment","补充材料":"supplementary material"}[visit[4]]
        return f"{visit[1]}Please visit {visit[2]} to {action} the {obj}.{visit[5]}"
    if not HAN.search(text):
        return text
    if len(text) > 480:
        pieces = []
        while len(text) > 480:
            boundaries = [m.end() for m in re.finditer(r"[。！？；，、\s]", text[:480])]
            cut = boundaries[-1] if boundaries and boundaries[-1] >= 180 else 480
            for marker in MARKERS.finditer(text):
                if marker.start() < cut < marker.end():
                    cut = marker.start() or marker.end()
                    break
            chunk, text = text[:cut], text[cut:]
            pieces.append(to_english(engine, chunk))
        return " ".join(pieces + [to_english(engine, text)])
    original = text
    text = expand_chinese_scales(text)
    custom = glossary_matches(getattr(engine,"glossary",()),text,True)
    for attempt in translation_attempts(engine,text,custom):
        prompt = "将以下文本翻译为英语，只输出译文。使用严谨自然的学术英语，保留数字、单位、引文和公式标记。"
        if "内孤立波" in text and "混合" in text:
            prompt += "海洋学术语“混合”译作 mixing，“内孤立波”译作 internal solitary waves。"
        if attempt:
            prompt += "保留否定、可能性、比较方向、显著性及相关与因果的区别，不改变数值与单位的对应关系。不要添加说明，逐字保留所有 <b数字> 标记和编号。"
        if custom:
            prompt += "必须使用指定译法：" + "，".join(f"{k} → {v}" for k,v in custom.items()) + "。"
        elif engine.assistance:
            hints = engine.assistance.hints(text)
            if hints:
                prompt += "可参考以下术语，须结合语境判断：" + "，".join(hints)
        # Insert unambiguous terminology into the source, not as extra prose
        # that a small translation model may echo into the output.
        prepared = text.replace("凌星深度", " transit depth ").replace("宿主恒星", " host star ")
        if "浓度" in text and ("检出限" in text or "检测限" in text):
            # Move the numeric modifier next to its noun so the threshold
            # cannot become the subject of the comparison.
            prepared = re.sub(r"浓度(低于|高于|小于|大于)(\s*\d+(?:\.\d+)?\s*(?:[μµnumk]?g|[微毫纳千]?克)\s*/\s*(?:[mμµ]?L|[毫微]?升))的(检出限|检测限)",
                              r"浓度\1\3（\2）",prepared)
        limit = min(2048,128 + len(text)*4)
        if attempt == 2:
            choice = engine.assistance.request(text,limit,review=True)
            if not choice:
                continue
        else:
            choice = engine.generate(text, prompt + "\n" + prepared.strip(), 0.2 * attempt,limit,attempt)
        value = choice["message"]["content"].strip()
        if (choice.get("finish_reason") != "length" and ENGLISH.search(value)
                and not HAN.search(value) and not BROKEN_MARKUP.search(MARKERS.sub("", value))
                and MARKERS.findall(text) == MARKERS.findall(value)
                and (not re.search(r"没有|未发现|并不|不适用|不存在|不能|无法|不超过", text)
                     or (re.search("不能确定|无法确定|尚不确定",text) and re.search(r"\b(?:uncertain|unclear|undetermined)\b",value,re.I))
                     or re.search(r"\b(?:no|not|never|without|cannot|unable|neither|lack|lacks|unsuitable|failed|at most)\b|n['’]t\b|≤", value, re.I))
                and glossary_ok(custom,value,True) and consistent(text, value)):
            return value
    # Recover individual sentences without silently accepting a dropped clause.
    parts = re.split(r"(?<=[。！？；])(?=\s*\S)", original)
    if 1 < len(parts) <= 16 and not MARKERS.search(original):
        return " ".join(to_english(engine, part) for part in parts)
    return original


class Inference:
    reverse = False

    def __init__(self, port, key):
        self.address = f"http://127.0.0.1:{port}"
        self.key = key
        self.client = build_opener(ProxyHandler({}))
        self.document_context = ""
        self.declared = frozenset()
        self.pending = {}
        self.failure = None
        self.on_retry = None
        self.glossary = ()
        self.assistance = None
        self.local_slots = None
        self.lock = Lock()

    def configure(self, assistance):
        self.assistance = assistance
        if assistance.cloud and assistance.accelerate:
            self.local_slots = BoundedSemaphore(self.workers)
            self.workers += 2

    def generate(self, text, prompt, temperature, limit, attempt):
        payload = {"messages": [{"role":"user","content":prompt}],
                   "temperature":temperature,"max_tokens":limit}
        if self.local_slots is None:
            return self.call("/v1/chat/completions", payload, timeout=240)["choices"][0]
        if not self.local_slots.acquire(blocking=False):
            if not attempt and len(text) >= 24 and not re.search(r"ZXNAME|ZXREL|ZQVAR|https?://|\S@\S",text) and not glossary_matches(self.glossary,text,self.reverse):
                choice = self.assistance.request(text,limit)
                if choice is not None:
                    return choice
            self.local_slots.acquire()
        try:
            return self.call("/v1/chat/completions", payload, timeout=240)["choices"][0]
        finally:
            self.local_slots.release()

    def learn_names(self, blocks):
        # Called before the worker pool starts, never during inference.
        if self.assistance and self.assistance.terms and not self.assistance.started:
            blocks = list(blocks)
            self.assistance.prefetch(" ".join(blocks)[:200000], set(TERMS.values()) if self.reverse else TERM_LOOKUP)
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
        for attempt in range(2):
            try:
                with self.client.open(request, timeout=timeout) as response:
                    return json.load(response)
            except (TimeoutError, URLError, ConnectionError) as exc:
                if route == "/health":
                    raise
                if not attempt:
                    if self.on_retry:
                        self.on_retry()
                    time.sleep(1)
                    continue
                self.failure = exc
                raise

    def translate(self, text, *, label_unit=False, context="", preceding=None):
        # Share identical requests only within the lifetime of this document.
        key = (self.reverse, text, label_unit, context, preceding, self.document_context, self.declared)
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
            value = to_english(self, text) if self.reverse else self._translate(text, label_unit, context, preceding)
        except BaseException as exc:
            future.set_exception(exc)
            with self.lock:
                self.pending.pop(key, None)
            raise
        future.set_result(value)
        return value

    def _translate(self, text, label_unit, context, preceding):
        plain = text.strip()
        custom = glossary_matches(self.glossary,plain,False)
        if plain.casefold() in custom:
            return custom[plain.casefold()]
        if plain == "LETTER" and getattr(self,"journal_letter",False):
            return "研究快报"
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
        if not label_unit and preceding is None and len(body) > 1050 and "</b" not in body:
            chunks = paragraph_chunks(body)
            if len(chunks) > 1:
                chinese = []
                previous = ""
                for chunk, last_sentence in chunks:
                    translated = self.translate(chunk, context=context, preceding=previous)
                    if translated == chunk and not MARKERS.search(body):
                        break
                    if translated and translated[-1] not in "。！？.!?）”’":
                        translated += {".": "。", "!": "！", "?": "？"}.get(chunk[-1], "")
                    chinese.append(translated)
                    previous = last_sentence
                else:
                    joined = "".join(chinese)
                    if (Counter(MARKERS.findall(body)) == Counter(MARKERS.findall(joined))
                            and consistent(body, joined) and HAN.search(joined)):
                        return prefix + joined
        lowered = body.casefold()
        scope = " ".join((body, context, preceding or "", self.document_context))
        custom = glossary_matches(self.glossary,body,False)
        hints = term_hints(body, scope)
        hints.update(custom)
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
        if self.assistance and not custom:
            terms.extend(self.assistance.hints(body))
        glossary = "\n".join(terms)
        protected = MARKERS.findall(body)
        notes = []
        if re.search(r"\b\d+ years?\b",lowered):
            notes.append("年数保留阿拉伯数字，不要改写为汉字数字。")
        if re.search(r"\bfalse (?:positives|negatives)\b",lowered):
            notes.append("false positives 和 false negatives 分别指假阳性和假阴性，未提及 rate 时不要加“率”。")
        if custom:
            notes.append("必须使用指定译法：" + "，".join(f"{k} → {v}" for k,v in custom.items()))
        if re.search(r"[<>≥≤≈]\\s*\\d", body):
            notes.append("务必保留数值前的比较符号和约等号，不改成文字。")
        if MARINE.search(scope) and re.search(r"\bmode-\d\b",lowered):
            notes.append("mode-N 表示第 N 模态，请保留阿拉伯数字。")
        if MARINE.search(scope) and "travel time" in lowered:
            notes.append("此处 travel time 指波的传播时间，moored 指锚系观测。")
        if re.search(r"factor[- ]of[- ]two agreement",lowered):
            notes.append("factor-of-two agreement 表示较大值不超过较小值的两倍，可译为两者相差在两倍以内。")
        if "subsurface" in hints:
            notes.append("此处指海面以下的水体，不能译作地下。")
        if NO_EVIDENCE.search(body):
            notes.append("保留证据强度。found no 或 did not find 表示未发现，不可改写为证实不存在。")
        if len(self.document_context.split()) >= 3:
            notes.append(f"文档题目仅供参考：{self.document_context}")
        if context:
            kind = "表头及相邻单元格" if label_unit else "原文强调的词或标签"
            notes.append(f"{kind}，仅供判断含义：{context[:200]}")
        if preceding and re.match(r"^(?:It|They|This|These|Such|That|Those|He|She)\b",body):
            notes.append(f"上一句仅供衔接和判断指代，不要重复翻译：{preceding[-320:]}")
        if not names and not custom:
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
        for attempt in translation_attempts(self,body,custom):
            guidance = "\n".join(notes) + "\n\n" if notes else ""
            if attempt:
                guidance += "请保留否定、可能性、升降方向及相关与因果的区别。完整翻译每句话，不省略任何分句。保留数值、单位缩写、不等号及正负号。\n"
                if protected:
                    guidance += "逐字保留下列占位符：" + json.dumps(protected, ensure_ascii=False) + "\n"
            prompt_body = (re.sub(r"(?<=[a-zA-Z])(?=<b\d+>)|(?<=\>)(?=[a-zA-Z])", " ", body)
                           if PDF_TAG.search(body) and "</b" not in body else body)
            aliases = {}
            if attempt == 1 and names and "ZXNAME" not in scope:
                aliases = {name: f"ZXNAME{i}Z" for i, name in enumerate(names)}
                prompt_body = match_name.sub(lambda m: aliases[m[0]], body)
                guidance += "专名已编码，逐字保留所有 ZXNAME 编码。\n"
            # A retry with protected symbols avoids silently relaxing > to ≥.
            comparisons = {}
            if attempt == 1 and "ZXREL" not in prompt_body and re.search(r"[<>≤≥≈]\s*\d",MARKERS.sub("",prompt_body)):
                def protect_relation(match):
                    if match[0].startswith("<b") or match[0].startswith("</"):
                        return match[0]
                    key = f"ZXREL{len(comparisons)}Z"
                    comparisons[key] = match[0]
                    return " "+key+" "
                prompt_body = re.sub(r"</?b\d+>|[<>≤≥≈]\s*[+−-]?\d+(?:,\d{3})*(?:\.\d+)?%?",protect_relation,prompt_body)
                guidance += "ZXREL 编码代表数量，请逐字保留，不要另加比较词。\n"
            request = instruction + "\n" + guidance + ("待译原文：\n" if guidance else "") + prompt_body
            if attempt == 2:
                choice = self.assistance.request(body,max_tokens,review=True)
                if not choice:
                    continue
            else:
                choice = self.generate(body, request, 0 if attempt == 0 else 0.25, max_tokens, attempt)
            value = choice["message"]["content"].strip()
            if comparisons:
                if any(value.count(k)!=1 for k in comparisons):
                    continue
                for key, relation in comparisons.items():
                    value=value.replace(key, relation)
                if "ZXREL" in value:
                    continue
            for name, alias in aliases.items():
                value = value.replace(alias, name)
            if aliases and "ZXNAME" in value:
                continue
            if names and Counter(match_name.findall(value)) != expected:
                continue
            if re.search(r"factor[- ]of[- ]two agreement",lowered):
                value = re.sub(r"(?:存在|具有)?两倍的?一致性", "相差在两倍以内", value)
            if comparisons:
                value = re.sub(r"高至\s*(?=>\d)", "高度", value)
                if re.search(r"(?:小于|大于|不超过|低于|超过|至多|至少)\s*[<>≥≤]",value):
                    continue
            if MARINE.search(scope) and re.search(r"\bmode-\d\b",lowered):
                value = re.sub(r"(?:模式|模态)-(\d)(?!\d)",r"第\1模态",value)
                value = re.sub(r"真第(\d)模态",r"真实的第\1模态",value)
            if "semidiurnal beam" in hints and "semidiurnal beam" not in custom:
                value = value.replace("半日节律波束","半日潮波束")
            if "diurnal energy flux" in hints and not custom:
                value = re.sub(r"(?<![全半])日能量通量","全日潮能量通量",value)
            if "dongsha plateau" in lowered:
                value = re.sub(r"东沙(?:高原|高地|平台)", "东沙台地", value)
            if "nonhydrostatic" in lowered:
                value = value.replace("非非静力", "非静力")
            if "excluded from" in lowered:
                value = re.sub(r"(排除在[^，。；]{1,32})中之外", r"\1之外", value)
            if re.search(r"\bvisits?\b",lowered) and not re.search(
                    r"\b(?:patient\w*|hospital\w*|clinic\w*|medic\w*|health\w*|doctor\w*|physician\w*|care|outpatient\w*|emergency|dental)\b",scope,re.I):
                value = value.replace("就诊时长","停留时间").replace("就诊时间长短","停留时间长短")
            if acoustic_label:
                value = re.sub(r"闹钟(?:声)?|警报(?!声)|报警声", "警报声", value)
            if (choice.get("finish_reason") != "length" and re.search(r"[\u3400-\u9fff]", value)
                    and (not acoustic_label or "警报声" in value)
                    and not BROKEN_MARKUP.search(MARKERS.sub("", value))
                    and value.count("→") == body.count("→")
                    and sorted(MARKERS.findall(value)) == sorted(protected)
                    and glossary_ok(custom,value,False)
                    and not ("subsurface" in hints and "地下" in value and "ground" not in lowered and "subsurface" not in custom)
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
    return measurements(expand_chinese_scales(source)) == measurements(expand_chinese_scales(translated))


def measurements(text):
    # Compare numeric month-year dates with their spelled-out counterparts.
    clean = MARKERS.sub("", text)
    clean = re.sub(r"(?<=\d)\s*(?:percent|per cent)\b(?!\s+points?\b)", "%", clean, flags=re.I)
    clean = re.sub(r"百分之\s*(\d+(?:\.\d+)?)",r"\1%",clean)
    clean = re.sub(r"(?<=月)0([1-9])(?=日)",r"\1",clean)
    clean = re.sub(r"\b0([1-9]) (?=(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}\b)",r"\1 ",clean)
    if re.search(r"(?:19|20)\d\d\b",clean):
        for number,name in enumerate("January February March April May June July August September October November December".split(),1):
            clean = re.sub(r"\b"+name+r"\s*[-–]\s*(?=[A-Z][a-z]+ (?:19|20)\d\d\b)",str(number)+" ",clean)
            clean = re.sub(r"\b"+name+r" (?=(?:19|20)\d\d\b)",str(number)+" ",clean)
    return Counter(re.sub(r"[\s,]", "", value).replace("％", "%").replace("−", "-").casefold()
                   for value in NUMBER.findall(clean))


@contextmanager
def local_inference(root, model, folder):
    workers = 1 if "--batch" in sys.argv[5:] else worker_count()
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
            "--api-key", key, "--threads", str(min(4, max(1,(os.cpu_count() or 4)//2)) if "--batch" in sys.argv[5:] else min(8, os.cpu_count() or 4)),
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


@contextmanager
def resource_lock(root, status):
    # Windows releases this file lock even when a running job is canceled.
    if os.name != "nt":
        yield
        return
    import msvcrt
    root.mkdir(exist_ok=True,parents=True)
    with (root / "prepare.lock").open("a+b") as handle:
        handle.seek(0)
        while True:
            try:
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
                break
            except OSError as exc:
                if exc.errno not in (13,11,36):
                    raise
                progress(status,stage="正在等待其他文档准备共享组件…")
                time.sleep(0.6)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)


def prepare_model(root, status):
    with resource_lock(root,status):
        return prepare_model_locked(root,status)


def prepare_model_locked(root, status):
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


def lost_pdf_details(source, result):
    """Compare visible numeric tokens after layout, including standalone citations."""
    import unicodedata

    def tokens(text):
        text = expand_chinese_scales(unicodedata.normalize("NFKC", text))
        text = text.replace("−", "-").replace("<=", "≤").replace(">=", "≥")
        return Counter(re.sub(r"[\s,]", "", x) for x in re.findall(
            r"(?:[≤≥=]\s*)?[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*%)?", text))
    return bool(tokens(source) - tokens(result))


def english_review_needed(text, words):
    if re.search(r"[㐀-鿿]{6}", text):
        return True
    # Only flag split words when the unsplit spelling occurred in model output.
    lines = text.splitlines()
    for before, after in zip(lines, lines[1:]):
        left = re.search(r"[A-Za-z]+$", before)
        right = re.match(r"[a-z]+", after)
        if left and right and left[0] + right[0] in words:
            return True
    return False


async def translate_layout(source, output, status, translator, *, semantic=False, workers=1, engine=None):
    from babeldoc.docvision.doclayout import OnnxModel
    from babeldoc.format.pdf.high_level import async_translate
    from babeldoc.format.pdf.translation_config import TranslationConfig, WatermarkOutputMode
    from babeldoc.translator.translator import BaseTranslator, set_translate_rate_limiter

    reverse = getattr(engine, "reverse", False)
    lang_in, lang_out = ("zh-CN", "en") if reverse else ("en", "zh-CN")
    meter = None
    translated_words = set()

    def report_body():
        stage = f"正在翻译正文 · 已处理 {adapter.completed} 个文本块"
        if adapter.references:
            stage += f" · 已保留 {adapter.references} 个参考文献块"
        progress(status, stage=stage, blocks=adapter.completed,
                 percent=meter.percent, estimated=True)

    def retry_notice():
        with report_lock:
            progress(status, stage="本地模型请求超时或连接中断，正在自动重试（1/1）…")

    if engine:
        engine.on_retry = retry_notice

    class Adapter(BaseTranslator):
        name = "paper-zh-local"
        translated = 0
        retained = 0

        def do_llm_translate(self, text, rate_limit_params=None):
            # Use BabelDOC's paragraph and formula reconstruction directly.
            raise NotImplementedError

        def do_translate(self, text, rate_limit_params=None):
            if not (HAN if reverse else ENGLISH).search(text):
                return text
            reference = not reverse and bibliography_block(text)
            if reference or pdf_metadata(text):
                with report_lock:
                    if reference:
                        self.references += 1
                    meter.update(text, skipped=True)
                    report_body()
                return text
            credited = 0
            def sentence_done(sentence):
                nonlocal credited
                with report_lock:
                    before = meter.percent
                    meter.update(sentence)
                    credited += meter.weight(sentence)
                    if meter.percent != before:
                        report_body()
            result = pdf_translate(engine, text, sentence_done) if engine and not reverse else translator(text)
            with report_lock:
                meter.update(text, credited=credited)
                self.record(text, result)
                if engine and result != text:
                    engine.pdf_pairs.append((text,result))
                report_body()
            return result

        completed = 0
        references = 0

        def record(self, text, result):
            self.completed += 1
            if reverse:
                translated_words.update(re.findall(r"[A-Za-z]{4,}", result))
                if result != text and ENGLISH.search(result):
                    self.translated += 1
                if HAN.search(result):
                    self.retained += 1
                return
            if re.search(r"[\u3400-\u9fff]", result) and result != text:
                self.translated += 1
                if ENGLISH_RUN.search(result):
                    self.retained += 1
            elif len(re.findall(r"\b[A-Za-z]+\b", text)) >= 4 and not pdf_metadata(text):
                self.retained += 1

    report_lock = Lock()
    progress(status, stage="正在分析分栏、图表和公式…")
    set_translate_rate_limiter(12)
    adapter = Adapter(lang_in, lang_out, True)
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
        meter = TextProgress(layout_source, reverse)
        config = TranslationConfig(
            translator=adapter, input_file=layout_source, lang_in=lang_in, lang_out=lang_out,
            doc_layout_model=OnnxModel.from_pretrained(), output_dir=working, no_dual=True,
            min_text_length=2,
            use_rich_pbar=False, qps=12, pool_max_workers=workers, auto_extract_glossary=False,
            watermark_output_mode=WatermarkOutputMode.NoWatermark, report_interval=0.35,
        )
        labels = {
            "Parse PDF and Create Intermediate Representation": "正在读取 PDF 页面",
            "DetectScannedFile": "正在检查扫描页",
            "Parse Page Layout": "正在分析版面",
            "Parse Paragraphs": "正在识别段落",
            "Parse Formulas and Styles": "正在识别公式和样式",
            "Typesetting": "正在排版译文",
            "Add Fonts": "正在嵌入字体",
            "Generate drawing instructions": "正在绘制译文",
            "Subset font": "正在整理字体",
            "Save PDF": "正在保存 PDF",
        }
        async for event in async_translate(config):
            kind = event["type"]
            if engine and engine.failure:
                raise engine.failure
            if kind.startswith("progress"):
                name = event.get("stage")
                total = max(0, event.get("stage_total") or 0)
                current = max(0, min(total, event.get("stage_current") or 0))
                with report_lock:
                    if name == "Translate Paragraphs":
                        if not adapter.completed:
                            report_body()
                    else:
                        label = labels.get(name, "正在处理版面")
                        if total:
                            label += f" · {current} / {total}"
                        progress(status, stage=label, step=current,
                                 percent=100 if name in ("Typesetting", "Add Fonts", "Generate drawing instructions", "Subset font", "Save PDF") else 0)
            elif kind == "error":
                raise RuntimeError(str(event.get("error") or "Layout translation failed"))
            elif kind == "finish":
                rendered = event["translate_result"].mono_pdf_path
                if not rendered or not (adapter.translated or replacements):
                    raise PaperError("未生成有效译文。请核对翻译方向，检查正文能否复制，或尝试将可复制的正文另存为 TXT 后翻译。")
                verify_layout(source, rendered)
                if replacements:
                    from semantic_layout import finish

                    finish(rendered, output, replacements)
                    verify_layout(source, output)
                else:
                    shutil.copyfile(rendered, output)
                progress(status, stage="正在检查译文中的未译段落…", percent=100)
                if reverse:
                    import pymupdf
                    with pymupdf.open(source) as original, pymupdf.open(output) as result:
                        pages = [p.number + 1 for before, p in zip(original, result)
                                 if english_review_needed(p.get_text(), translated_words)
                                 or lost_pdf_details(before.get_text(), p.get_text())]
                else:
                    pages = review_pages(output)
                if engine:
                    save_alignment(engine, output)
                progress(status, stage="原版式译文已生成", percent=100, retained=adapter.retained,
                         reviewPages=pages, blocks=adapter.completed, references=adapter.references)
                return
        raise RuntimeError("Layout engine exited without a result")


def save_alignment(engine, output):
    # An optional reader index must never prevent saving a valid translation.
    try:
        from alignment import index_pdf
        pairs = list(engine.pdf_pairs)
        for key,future in engine.pending.items():
            if future.done() and not future.exception():
                pairs.append((key[1],future.result()))
        data = index_pdf(output, pairs, engine.reverse)
        if data:
            output.with_suffix(".pairs.json").write_text(json.dumps(data,ensure_ascii=False),"utf8")
    except Exception as exc:
        print("Reader index unavailable:",type(exc).__name__,file=sys.stderr)


def verify_layout(source, rendered):
    import pymupdf

    with pymupdf.open(source) as original, pymupdf.open(rendered) as result:
        if len(original) != len(result):
            raise RuntimeError("Translated page count differs from the original")
        for before, after in zip(original, result):
            if abs(before.rect.width - after.rect.width) > 0.5 or abs(before.rect.height - after.rect.height) > 0.5:
                raise RuntimeError(f"Page {before.number + 1} size differs from the original")


def main(source, output, status, root, quick=False, reverse=False, online=False, cloud=False, review=False):
    global network
    network = Assistance(reverse, online, cloud, review)
    if source.suffix.lower() != ".pdf":
        from document_formats import FORMATS, translate_document

        if source.suffix.lower() not in FORMATS:
            raise PaperError("暂不支持此文件格式。")
        model = prepare_model(root.parent / "resources", status)
        progress(status, stage="正在加载离线学术模型…")
        with local_inference(root, model, status.parent) as engine:
            engine.reverse = reverse
            engine.configure(network)
            translate_document(source, output, status, engine.translate, workers=engine.workers, learn=engine.learn_names, reverse=reverse, report=progress)
        return

    import pymupdf

    progress(status, stage="正在读取 PDF…")
    with pymupdf.open(source) as pdf:
        if pdf.needs_pass:
            raise PaperError("请先解锁加密 PDF，再生成原版式译文。")
        if not any((HAN if reverse else ENGLISH).search(p.get_text()) for p in pdf):
            raise PaperError("未找到可提取的" + ("中文" if reverse else "英文") + "。请检查翻译方向，扫描件请先 OCR。")
        if online:
            network.prefetch(" ".join(page.get_text() for page in pdf)[:200000],
                             set(TERMS.values()) if reverse else TERM_LOOKUP)
        journal_letter = bool(re.search(r"\bdoi\s*:\s*10\.|\bNATURE\b", pdf[0].get_text(),re.I))
        symbols = pdf_symbol_map(pdf)
        spaces = pdf_spaces(pdf)
        declared = {name for page in pdf for name in DECLARED.findall(page.get_text())}
        title = (pdf.metadata.get("title") or source.stem)[:240]
    resources = root.parent / "resources"
    cache = resources / "layout-cache"
    seed = root / "layout-seed"
    progress(status, stage="正在准备版面识别组件…")
    with resource_lock(resources,status):
        if seed.is_dir():
            for asset in seed.rglob("*"):
                if asset.is_file():
                    target = cache / asset.relative_to(seed)
                    if not target.is_file():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        temp = target.with_name(target.name+".part")
                        shutil.copyfile(asset, temp)
                        temp.replace(target)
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
        engine.reverse = reverse
        engine.configure(network)
        engine.pdf_pairs = []
        engine.journal_letter = journal_letter
        engine.symbols = symbols
        engine.spaces = spaces
        engine.declared = frozenset(sorted(declared)[:512])
        engine.document_context = title
        if reverse:
            from semantic_layout import english_layout
            progress(status, stage="正在分析版面…")
            count = english_layout(source, output, cache / "fonts", engine,
                                   lambda **state: progress(status, **state))
            if count:
                verify_layout(source, output)
                with pymupdf.open(source) as original, pymupdf.open(output) as result:
                    pages = [p.number + 1 for before, p in zip(original, result)
                             if lost_pdf_details(before.get_text(), p.get_text())]
                if engine:
                    save_alignment(engine, output)
                progress(status, stage="原版式译文已生成", percent=100, retained=0,
                         reviewPages=pages, blocks=count)
                return
        asyncio.run(translate_layout(source, output, status, engine.translate, semantic=not reverse, workers=engine.workers, engine=engine))


def explain_error(exc):
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, TimeoutError):
        return "本地模型请求超时，重试后仍未响应。请关闭占用较高的程序，或拆分文档后重试。"
    if isinstance(exc, (ConnectionError, URLError)):
        return "本地模型服务连接异常，重试未成功。请检查可用内存及安全软件拦截记录。"
    if isinstance(exc, MemoryError) or getattr(exc, "winerror", None) in (8, 14, 1455):
        return "可用内存不足。请关闭其他大型程序，或拆分文档后重试。"
    if getattr(exc, "errno", None) == 28 or getattr(exc, "winerror", None) == 112:
        return "磁盘空间不足。请清理系统盘和文库所在盘后重试。"
    if isinstance(exc, PermissionError):
        return "文件访问被拒绝。请检查文件占用情况和目录写入权限。"
    if isinstance(exc, FileNotFoundError):
        return "找不到文档或运行组件。请确认附件已下载，检查安全软件隔离记录。"
    if type(exc).__name__ in ("FileDataError", "EmptyFileError"):
        return "PDF 为空或无法解析，请重新下载文件，确认能正常打开。"
    return f"错误类型 {type(exc).__name__}。请提供当前阶段、插件版本和此错误类型以便排查。"


if __name__ == "__main__":
    source, output, status, root = map(Path, sys.argv[1:5])
    try:
        main(source, output, status, root, quick="--quick" in sys.argv[5:], reverse="--to-en" in sys.argv[5:],
             online="--terms" in sys.argv[5:], cloud="--cloud" in sys.argv[5:], review="--review" in sys.argv[5:])
    except PaperError as error:
        progress(status, error=str(error), retryable=False)
        sys.exit(2)
    except ModelDownloadError as error:
        progress(status, error=str(error), retryable=True)
        sys.exit(3)
    except Exception as exc:
        from contextlib import suppress
        with suppress(OSError):
            (status.parent / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        try:
            stage = json.loads(status.read_text(encoding="utf-8")).get("stage")
        except (OSError, ValueError):
            stage = None
        message = f"翻译在「{stage.rstrip('…。')}」阶段失败。" if stage else "原版式翻译失败。"
        progress(status, error=message + explain_error(exc), retryable=True)
        sys.exit(1)
