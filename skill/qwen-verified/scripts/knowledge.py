"""Transient, line-cited retrieval across current local topic pages."""
from collections import Counter
from functools import lru_cache
from math import log
import json, re, unicodedata
from bridge import pages

def norm(s):
    return unicodedata.normalize('NFKC',s).lower().replace(' ','')
def terms(s):
    tokens=[]
    for word in re.findall(r'[\u4e00-\u9fff]+|[a-z0-9]+',norm(s)):
        if word.isascii():tokens.append(word)
        else:
            tokens.extend(word[i:i+n] for n in (2,3) for i in range(len(word)+1-n))
    return tokens
@lru_cache(maxsize=1)
def index():
    freq=Counter();lines=[]
    for doc,body in pages().items():
        title=doc.split('/')[-1][:-3]
        heading=''
        for i,text in enumerate(body,1):
            if text.startswith('#'):
                heading=text.strip('# ')[:85]
                continue
            if len(text)<7 or i<6 or text.startswith(('最后核验','检索摘要','结构更新','aliases:')):continue
            words=Counter(terms(text))
            freq.update(words.keys())
            lines.append((doc,title,i,text,heading,words))
    return lines,{k:log(1+(len(lines)-n+0.5)/(n+0.5)) for k,n in freq.items()}
def retrieve(q,k=7):
    lines,idf=index()
    q=norm(q.split('最终仅输出')[0].replace('依据本机Obsidian笔记查证。',''))
    keys=set(terms(q))
    cache={};result=[]
    for doc,title,i,text,h,tf in lines:
        if (doc,h) not in cache:
            a=set(terms(title));b=set(terms(h))
            cache[doc,h]=(sum(idf.get(t,2)*(.52*(t in a)+.48*(t in b and t not in a)) for t in keys)+(20 if norm(title) in q else 0),a)
        hits=keys & tf.keys()
        if not hits:continue
        base,title_words=cache[doc,h]
        score=sum(idf[t]*(.11 if t in title_words else 1)*tf[t]*2.25/(tf[t]+1.25*(.55+.45*len(tf)/160)) for t in hits)
        score+=base
        if doc.startswith('00-索引/'):score*=.60
        if score>7:result.append((score,doc,i,h,text))
    selected=[];seen=set()
    for score,doc,num,heading,s in sorted(result,reverse=True):
        if s in seen:continue
        seen.add(s)
        selected.append((f'{doc}:{num}',heading,s))
        if len(selected)>=k:break
    return selected
def supported(answer,refs):
    try:values=json.loads(answer)
    except ValueError:return []
    if not isinstance(values,list) or any(type(x) not in (float,int) for x in values):return []
    if not values:return []
    docs={}
    for src,h,text in sorted(refs,key=lambda r: 0 if '当前版本' in r[1] else (2 if '历史' in r[1] or '前期' in r[1] else 1)):
        txt=re.sub(r'(?<=\d),(?=\d{3}(?:\D|$))','',norm(text))
        txt=re.sub(r'(?<=\d)-(?=\d{2}-\d{2})','',txt)
        txt=re.sub(r'(\d{6})-(\d{2})',r'\1\2',txt)
        txt=re.sub(r'(?<!\d)0(\d):00',r'\1:00',txt)
        tokens=set(re.findall(r'\d+(?:\.\d+)?',txt))
        hits={v for v in values if str(v) in tokens}
        if hits:docs.setdefault(src.rsplit(':',1)[0],[]).append((src,hits))
    # Do not stitch unrelated notes or accept 8 from 12.8 as corroboration.
    best=[]
    for lines in docs.values():
        remaining=set(values);found=[]
        while remaining:
            src,hits=max(lines,key=lambda item:len(item[1]&remaining))
            if not hits&remaining:break
            remaining-=hits
            found.append(src)
        if not remaining and (not best or len(found)<len(best)):best=found
    return best
