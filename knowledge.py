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
def lexical(q,k=7):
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

def expand(q):
    # Alternate terms for technical notes. They only affect recall, never evidence.
    synonyms={'报警':'告警','每天':'每日','挪盘':'迁移 归档','差值哈希':'dHash','均值':'平均',
      '分辨率':'像素','图片':'图像','红绿蓝':'RGB','每秒帧数':'帧率','内存不足':'OOM',
      '冷跑':'零缓存','冷启动':'首次启动','百万':'1M','安装包':'APK','显存':'VRAM',
      '重启':'重启 启动','失败重跑':'重试','召回':'检索','向量':'embedding','推理速度':'tok/s',
      '睡眠':'休眠','访问令牌':'token','本地':'本机','定时':'计划任务','轮询':'周期检查'}
    def day(m):
        def n(s):
            a='零一二三四五六七八九'
            if '十' not in s:return a.index(s)
            l,r=s.split('十')
            return (a.index(l) if l else 1)*10+(a.index(r) if r else 0)
        return f'{n(m[1])}月{n(m[2])}日'
    q=re.sub(r'([一二三四五六七八九]|一?十[一二]?)月([一二三四五六七八九]|[一二三]?十[一二三四五六七八九]?)日',day,q)
    return q+' '+' '.join(t for s,t in synonyms.items() if s in q)
def retrieve(q,k=7):
    from semantic import scores,key
    lines,_=index()
    query=re.split(r'最终仅输出|仅返回(?:一个|对应)|仅输出|只输出',q)[0]
    query=re.sub(r'^(?:依据本机Obsidian笔记查证。|帮我翻翻笔记，|查一下笔记|查笔记。?)','',query)
    query=expand(query)
    lex=lexical(query,max(48,k*3))
    dense=scores(query,lines)
    if not dense:return lex[:k]
    sem=[]
    for d,title,i,t,h,tf in lines:
        sim=dense.get(key(d,h,t),-1.)
        if sim>=.32:sem.append((sim,(f'{d}:{i}',h,t)))
    sem.sort(reverse=True)
    # Reciprocal rank fusion, then re-score with exact names, dates and duplicate penalties.
    ranks={}
    for n,ref in enumerate(lex):ranks[ref]=1.2/(12+n)
    for n,(sim,ref) in enumerate(sem[:max(40,k*4)]):
        ranks[ref]=ranks.get(ref,0)+1/(12+n)+max(0,sim-.48)*.10
    tokens=set(re.findall(r'[a-z][a-z0-9_-]{2,}|[0-9]{1,2}月[0-9]{1,2}日|[0-9]+\.\d+',query.lower()))
    current=bool(re.search('当前|最新|现行|最后一次',query))
    dates=re.findall(r'(\d{1,2})月(\d{1,2})日',query)
    def weight(ref):
        src,h,t=ref
        body=norm(src+h+t)
        w=ranks[ref]+min(.035,sum(.012 for x in tokens if x in body))
        if dates and any(re.search(fr'(?:^|\D)0?{int(m)}(?:月|-|/)0?{int(d)}(?:日|\D|$)',body) for m,d in dates):w+=.045
        if '副本' in src and '副本' not in query:w*=.45
        if src.startswith('00-索引/'):w*=.55
        if current and re.search('已废弃|已失效|已过时|旧版|历史|前期',h+t[:30]):w*=.6
        if '当前版本' in h:w+=.009
        if re.search('评测|回归集|复核技能|检索测试',h) and not re.search('评测|复核|测试',query):w*=.62
        return w
    # Keep nearby lines from the winning section available for facts split over steps.
    result=[];seen=set()
    order=sorted(ranks,key=weight,reverse=True)
    if order and k>=6:
        top,head,_=order[0]
        doc,num=top.rsplit(':',1)
        adjacent=[(f'{d}:{i}',h,t) for d,_,i,t,h,_ in lines if d==doc and h==head and abs(i-int(num))==1]
        order[4:4]=adjacent
    for ref in order:
        if ref[2] in seen:continue
        result.append(ref);seen.add(ref[2])
        if len(result)>=k:break
    return result
def confirm(refs):
    from bridge import VAULT,safe
    valid=[]
    files={}
    for src,h,t in refs:
        doc,num=src.rsplit(':',1)
        p=VAULT/doc
        try:
            if p.resolve()!=p or not p.is_relative_to(VAULT) or p.stat().st_size>600000:continue
            if p not in files:files[p]=p.read_text('utf-8-sig').splitlines()
            if safe(files[p][int(num)-1])==t:valid.append((src,h,t))
        except (OSError,ValueError,IndexError):pass
    return valid
def cited_sources(answer,refs):
    # Check each numeric claim against its own referenced line(s), not the whole retrieval set.
    cited=set()
    for part in re.split(r'(?<=[。！？])(?!(?:\s*\[\d+\]))|\n+',answer):
        markers=[int(n) for n in re.findall(r'\[(\d+)\]',part)]
        if any(n<1 or n>len(refs) for n in markers):return []
        claim=re.sub(r'\[\d+\]|^\s*(?:[-*#]+|\d+[.、])\s*','',part)
        def atoms(text):
            t=re.sub(r'(?<=\d),(?=\d{3}(?:[^\d]|$))','',norm(text))
            return {x.lstrip('0') or '0' for x in re.findall(r'\d+(?:\.\d+)*',t)}
        nums=atoms(claim)
        if nums and not nums<=atoms(' '.join(refs[n-1][2] for n in markers)):return []
        cited.update(markers)
    if not cited or len(cited)>4:return []
    selected=[refs[n-1] for n in sorted(cited)]
    if confirm(selected)!=selected:return []
    return [f'[{n}] '+refs[n-1][0] for n in sorted(cited)]
