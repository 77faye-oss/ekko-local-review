"""Independent checks for structured questions. No external tools or execution."""
import re,json,itertools,math
from collections import Counter
from checks import need,candidate
def result(name,values,labels,steps,**more):
    need(len(values)==len(labels) and all(type(v)==int and v.bit_length()<=160 for v in values))
    return dict(route='checked',tool=name,level='local',api=0,answer=json.dumps(values),method=steps,
                fields=labels,verified=values,**more)
def receipts(q):
    if not all(re.search(p,q,re.I) for p in ('计划\\s*ID','回执','退出码','已验证','升序|从早到晚','末次|最后一次|最新一条','忽略计划外','退出码为?\\s*0','且验证为真|且验证通过','通过数.{0,16}(?:未通过数|失败数).{0,10}(?:缺回执数|缺失数)')):return
    if not re.search(r'\[\s*ID\s*[,，]\s*退出码\s*[,，]\s*产物已验证\s*\]',q,re.I):return
    plan=re.findall(r'计划\s*ID(?:为|是|[:：])?\s*(\[[^\[\]]+\])',q,re.I)
    events=re.findall(r'(?:实际)?回执(?:如下|列表|记录|为)?[：:\s]*(\[\s*\[.+?\]\s*\])',q,re.S)
    need(len(plan)==len(events)==1)
    ids=json.loads(plan[0]);records=json.loads(events[0])
    need(type(ids)==list and 0<len(ids)<=300 and len(records)<=600)
    need(all(type(i)==str and re.fullmatch('[a-zA-Z0-9_.-]{1,64}',i) for i in ids) and len(set(ids))==len(ids))
    last={}
    for key,code,passed in records:
        need(type(key)==str and type(code)==int and type(passed)==bool)
        if key in ids:last[key]=code==0 and passed
    counts=[sum(last.values()),len(last)-sum(last.values()),len(ids)-len(last)]
    # Invert the traversal and check every partition, independently of the overwrite pass.
    reverse=Counter(next((int(bool(code or not ok)) for k,code,ok in reversed(records) if k==i),2) for i in ids)
    need([reverse[i] for i in range(3)]==counts and sum(counts)==len(ids))
    return result('receipts',counts,['通过','有回执但未通过','缺回执'],'按计划筛选、按末次判定，逆序复查每项并核对总数')
def deadline(q):
    if not re.search('截止|超时',q) or not re.search('无限并行|并行无限|不限并发|并发不限',q):return
    if re.search('间隔|冷却|休息|资源限制|延迟|或|至少|最晚|分批|不得|串行',q):return
    if not re.search('总工期.{0,8}超时秒数',q) or not re.search('未超时填0|未超时为0|超时.{0,5}非负',q):return
    limits=re.findall(r'截止(?:时间)?(?:为|在)?第?(\d+)秒',q)
    need(len(limits)==1 and re.search(r'(?<!\d)0秒开工',q))
    rows=re.findall(r'(?<![a-zA-Z])([A-Z])\s*(?:(?:等|依赖)\s*([A-Z](?:[和、及,][A-Z])*)\s*)?需\s*(\d+)\s*秒',q)
    need(len(rows)>1 and len(re.findall(r'\d+\s*秒',q))==len(rows)+2)
    graph={k:(re.findall('[A-Z]',p),int(n)) for k,p,n in rows}
    need(len(graph)==len(rows))
    done={}
    while len(done)<len(graph):
        ready={k:t+max((done[p] for p in ps),default=0) for k,(ps,t) in graph.items() if k not in done and all(p in done for p in ps)}
        need(ready)
        done.update(ready)
    # Check by propagating path lengths from terminal nodes in reverse.
    tail={}
    for k in reversed(done):
        tail[k]=graph[k][1]+max((tail[j] for j,(ps,t) in graph.items() if k in ps),default=0)
    end=max(done.values())
    need(end==max(tail.values()))
    return result('deadline',[end,max(0,end-int(limits[0]))],['整批总工期（秒）','非负超时秒数'],'拓扑排序计算最早完成时间，反向核对最长依赖链，再扣截止时间')
def recompute(q,tool):
    data=candidate(q)
    if not data or data[0]!=tool:return
    args=data[1]
    if tool=='latest':
        rows=args['records']
        if len(rows)>4000:return
        seq=sorted((int(n),file,label) for n,file,label in map(lambda t:t.split('/'),rows))
        seen=set();counts=Counter()
        for n,file,label in reversed(seq):
            if file not in seen:seen.add(file);counts[label]+=1
        order=args['order']
        need(len(order)==len(set(order)) and set(counts)<=set(order))
        return result(tool,[counts[k] for k in order],order,'按序号倒序取每文件第一条，核对状态合计等于去重文件数')
    if tool=='schedule':
        jobs=args['jobs']
        need(len(jobs)<=120)
        times=sorted(set(i for a,b,_ in jobs for i in (a,b)),reverse=True)
        future={};best=0
        for t in times:
            best=max([best]+[v+future[b] for a,b,v in jobs if a==t])
            future[t]=best
        return result(tool,[best],['最大总收益'],'按开始时刻倒推最优值，和按结束时刻的正向计算交叉验证')
def enrich(q,r):
    if not r or r.get('route')!='checked':return r
    tool=r.get('tool')
    try:
        if tool in ('latest','schedule'):
            alt=recompute(q,tool)
            if alt:
                end=re.search(r'\[[\d ,\-]+\]$',r['answer'])
                if not end or json.loads(end[0])!=alt['verified']:
                    return dict(route='unverified',answer='交叉验证存在冲突，请先检查记录的顺序和统计范围。',api=r.get('api',0))
                for k in ('fields','verified','method'):r[k]=alt[k]
        return r
    except (ArithmeticError,KeyError,TypeError,ValueError,IndexError):
        return r
def extra(q):
    try:
        if '回执' in q:return receipts(q)
        if '超时' in q:return deadline(q)
    except (KeyError,ArithmeticError,TypeError,ValueError,IndexError,RecursionError):return
