"""Opt-in network assistance. Never read credentials or start a request in offline mode."""
import json
import os
import re
from collections import Counter
from threading import BoundedSemaphore, Thread, Lock
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

AGENT = "PaperOfflineTranslate/4.1 (https://github.com/When-zh/zotero-paper-offline-zh)"
EN_TERM = re.compile(r"(?=\b([A-Za-z][A-Za-z-]{2,20}(?: [A-Za-z][A-Za-z-]{2,20})? "
                     r"(?:[Ss]ea|[Ss]trait|[Cc]urrent|[Oo]cean|[Bb]asin|[Rr]idge|[Pp]lateau|[Ww]aves?|"
                     r"[Tt]ides?|[Ff]lux|[Tt]heory|[Mm]odel|[Ee]ffect|[Mm]ethod|[Aa]lgorithm|"
                     r"[Tt]ransform|[Ff]unction|[Nn]etwork|[Pp]rocess|[Ee]quation|[Ii]ndex|[Pp]ressure))\b)")
ZH_TERM = re.compile(r"(?<![一-鿿])([一-鿿]{1,7}(?:海峡|洋流|环流|海盆|内波|方程|定理|定律|效应|算法|网络|变换|模型|函数|指数|通量|温度|压力))(?=[，。、；：\s]|$)")
STOP = {'the','and','for','our','from','with','this','these','that','using','into','which','its','between','are','can','has','was','were','each','their'}


def candidates(text, reverse, known):
    # Only bounded noun phrases. Exclude addresses, URLs, IDs and numbers.
    text = re.sub(r"\S*(?:@|https?://|www\.)\S*", " ", text[:200000])
    if not reverse:
        text = re.sub(r"(?<![A-Za-z])(?:" + "|".join(re.escape(k) for k in sorted(known,key=len,reverse=True))
                      + r")s?(?![A-Za-z])", " . ", text, flags=re.I) if known else text
    counts = Counter()
    for word in (ZH_TERM if reverse else EN_TERM).findall(text):
        term = word if reverse else word.casefold()
        if (term in known or term.rstrip('s') in known or len(term)>44 or
                STOP.intersection(term.split()) or re.search(r"[的了是和由对本该将与]",term)):
            continue
        counts[term] += 1
    return [word for word, n in counts.most_common(16) if n >= 2]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def send(request, timeout):
    with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
        return json.loads(response.read(256000))


def lookup(terms, reverse):
    source, target = ("zh","en") if reverse else ("en","zh")
    args = dict(action="query",prop="langlinks",lllang=target,lllimit=30,format="json",
                formatversion=2,titles="|".join(terms),redirects=1)
    url = "https://" + source + ".wikipedia.org/w/api.php?" + urlencode(args)
    query = send(Request(url,headers={"User-Agent":AGENT}),5)["query"]
    redirects = {item["from"].casefold():item["to"].casefold() for item in query.get("redirects",[])}
    accepted = {}
    for page in query.get("pages",[]):
        if page.get("ns")!=0:
            continue
        for link in page.get("langlinks",[]):
            value = link.get("title","")
            pattern = r"[A-Za-z][A-Za-z -]{1,44}" if reverse else r"[一-鿿·]{2,16}"
            if link.get("lang")==target and re.fullmatch(pattern,value):
                for term in terms:
                    if redirects.get(term.casefold(),term.casefold()) == page["title"].casefold():
                        accepted[term] = value
    return accepted


class Assistance:
    def __init__(self, reverse, terms=False, cloud=False, review=False):
        self.reverse = reverse
        self.terms = terms
        self.words = {}
        self.info = "待查词" if terms else ""
        self.started = False
        self.cloud = False
        self.cloud_info = ""
        self.lanes = BoundedSemaphore(2)
        self.accelerate = cloud
        self.review = review
        self.budget = 12000
        self.budget_lock = Lock()
        self.responses = 0
        if cloud or review:
            self.service = os.getenv("PAPER_ZH_SERVICE","")
            self.url = self.service or os.getenv("PAPER_ZH_CLOUD_URL","")
            self.model = os.getenv("PAPER_ZH_CLOUD_MODEL","")
            self.key = os.getenv("PAPER_ZH_CLOUD_KEY","")
            try:
                dest = urlsplit(self.url)
                self.cloud = bool(dest.scheme=="https" and dest.hostname and not dest.username and
                                  not dest.query and not dest.fragment and (self.service or (self.model and self.key)))
            except ValueError:
                pass
            self.cloud_info = "已启用云端辅助" if self.cloud else "云端配置不完整，使用本地翻译"

    def prefetch(self, text, known):
        if self.started or not self.terms:
            return
        terms = candidates(text,self.reverse,known)
        if not terms:
            self.info = "未发现需联网查询的高频术语"
            return
        self.started = True
        self.info = "后台查词中"
        def work():
            try:
                self.words = lookup(terms,self.reverse)
                self.info = f"查到 {len(self.words)} 个术语" if self.words else "未命中术语，使用本地词表"
            except Exception:
                self.info = "查词服务不可用，使用本地词表"
        Thread(target=work,daemon=True).start()

    def hints(self,text):
        body=text.casefold()
        return [f"{term} → {target}" for term,target in self.words.items()
                if (term in body if self.reverse else re.search(r"(?<![a-z])"+re.escape(term)+r"(?![a-z])",body))][:5]

    def status(self):
        return " · ".join(filter(None,(self.info,self.cloud_info)))

    def request(self, text, max_tokens, *, review=False):
        # PDF layout tokens can conceal part of a quantity or an equation.
        if re.search(r"</?b\d+>|\{\{?v?\d+\}?\}",text):
            return None
        if not self.cloud or not text.strip() or len(text)>2000 or (review and not self.review) or (not review and not self.accelerate):
            return None
        if not self.lanes.acquire(blocking=False):
            return None
        try:
            with self.budget_lock:
                if not self.cloud:
                    return None
                if self.budget < len(text):
                    self.cloud=False
                    self.cloud_info="本次云端用量已达上限，已切回本地"
                    return None
                self.budget -= len(text)
            target = "English" if self.reverse else "Simplified Chinese"
            instruction = ("Translate to academic "+target+". Output the translation only. "
                           "Preserve names, negations, citations, numbers, units and markup exactly.")
            hints = self.hints(text)
            if hints:
                instruction += " Terminology suggestions: "+", ".join(hints)
            payload=dict(model=self.model,temperature=0,max_tokens=max_tokens,
                         messages=[dict(role="system",content=instruction),dict(role="user",content=text)])
            headers={"Content-Type":"application/json","User-Agent":AGENT}
            if self.service:
                payload={"text":text,"reverse":self.reverse}
                if review:
                    payload["review"]=True
            else:
                headers["Authorization"]="Bearer "+self.key
            req=Request(self.url,data=json.dumps(payload).encode(),headers=headers)
            choice=send(req,12)["choices"][0]
            content=choice["message"]["content"]
            if not isinstance(content,str) or not content.strip() or len(content)>6000 or choice.get("finish_reason")!="stop":
                raise ValueError("Invalid translation response")
            with self.budget_lock:
                if self.cloud:
                    self.responses+=1
                    self.cloud_info=f"云端已返回 {self.responses} 段 · 本地校验"
            return choice
        except HTTPError as error:
            self.cloud=False
            self.cloud_info={429:"云端请求较多，已切回本地",403:"云端拒绝了请求，已切回本地"}.get(error.code,"云端不可用，已切回本地")
            return None
        except TimeoutError:
            self.cloud=False
            self.cloud_info="云端响应超时，已切回本地"
            return None
        except Exception:
            self.cloud=False
            self.cloud_info="云端不可用，已切回本地翻译"
            return None
        finally:
            self.lanes.release()
