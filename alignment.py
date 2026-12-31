"""Map exact translated text to PDF coordinates without changing PDF contents."""
import re
import unicodedata
from collections import defaultdict


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKC",s) if c.isalnum())


def candidates(pairs, reverse):
    from academic import SENTENCE_BREAK
    def split(s, zh):
        return re.split(r"(?<=[。！？])\s*(?=.)",s) if zh else SENTENCE_BREAK.split(s)
    found = defaultdict(set)
    for source,target in pairs:
        if source == target or re.search(r"ZQVAR\d+Z|ZXNAME\d+|ZXREL\d+",source):
            continue
        source,target = [re.sub(r"</?b\d+>"," ",t).strip() for t in (source,target)]
        left,right = split(source,reverse),split(target,not reverse)
        for src,dst in (zip(left,right) if len(left)==len(right) else [(source,target)]):
            key = norm(dst)
            if len(key)>=4 and key!=norm(src) and src and len(src)<=6000:
                found[key].add(src)
    return {k:next(iter(v)) for k,v in found.items() if len(v)==1}


def index_pdf(path,pairs,reverse):
    import pymupdf as pdf
    keys = defaultdict(list)
    for key,source in candidates(pairs,reverse).items():
        keys[key[:4]].append((key,source))
    result = {}
    with pdf.open(path) as doc:
        for page in doc:
            chars,loc = [],[]
            for block in page.get_text("rawdict",flags=pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]:
                for line in block.get("lines",[]):
                    for span in line["spans"]:
                        for ch in span["chars"]:
                            for c in norm(ch["c"]):
                                chars.append(c)
                                loc.append((id(line),ch["bbox"]))
            text = "".join(chars)
            hits = []
            i = 0
            while i<len(text):
                match = max(((key,src) for key,src in keys.get(text[i:i+4],()) if text.startswith(key,i)),
                            key=lambda item:len(item[0]),default=None)
                if not match:
                    i+=1
                    continue
                key,src=match
                lines={}
                for row,box in loc[i:i+len(key)]:
                    lines.setdefault(row,pdf.Rect(box)).include_rect(box)
                boxes=[[round(v,2) for v in rect * ~page.transformation_matrix] for rect in lines.values()]
                hits.append([src,boxes])
                i+=len(key)
            if hits:
                result[str(page.number+1)] = hits
    return result
