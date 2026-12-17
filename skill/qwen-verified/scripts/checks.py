"""Bounded, deterministic local tools. No Python or shell evaluation."""
import re, json, sqlite3, math, bisect, itertools
from fractions import Fraction
from collections import Counter

def need(test):
    if not test:raise ValueError('输入或校验未通过')
def rows(xs,n):
    need(type(xs)==list and 0<len(xs)<=5000)
    for x in xs:
        need(type(x)==list and len(x)==n and all(type(t)==int and 0<=t<=10**10 for t in x))
def half(value):
    return math.floor(value+Fraction(1,2))
def basket(prices,count,cap):
    need(type(prices)==list and 0<len(prices)<=128 and type(count)==type(cap)==int and 0<count<=min(48,len(prices)) and 0<=cap<=500000)
    need(all(type(x)==int and 0<x<=100000000 for x in prices))
    # One bit per reachable price, descending item count prevents reuse.
    tab=[1]+[0]*count
    mask=(1<<(cap+1))-1
    for p in prices:
        if p<=cap:
            for j in range(count,0,-1):tab[j]|=(tab[j-1]<<p)&mask
    best=tab[count].bit_length()-1
    need(best>=0)
    if math.comb(len(prices),count)<=50000:
        need(best==max(s for part in itertools.combinations(prices,count) if (s:=sum(part))<=cap))
    return [best]
def bill(items,percent,coupon):
    rows(items,2)
    need(type(percent)==type(coupon)==int and 0<=percent<=100 and coupon>=0)
    total=sum(n*p for n,p in items)
    due=(total*percent+50)//100-coupon
    need(due>=0 and due==half(Fraction(total*percent,100))-coupon)
    return [total,due]
def tpm(items):
    rows(items,2)
    need(all(p>0 for _,p in items))
    den=sum(p for _,p in items)
    rates=[Fraction(v*1000,p) for v,p in items]
    total=Fraction(sum(v for v,p in items)*1000,den)
    need(min(rates)<=total<=max(rates))
    return [half(total),half(sum(rates)/len(items))]
def schedule(jobs):
    rows(jobs,3)
    need(all(a<b for a,b,_ in jobs))
    seq=sorted(jobs,key=lambda t:t[1])
    ends=[];dp=[0];taken=[]
    for a,b,v in seq:
        prev=bisect.bisect_right(ends,a)
        take=dp[prev]+v>dp[-1]
        taken.append(prev if take else None)
        dp.append(dp[prev]+v if take else dp[-1])
        ends.append(b)
    pos=len(seq);total=0;last=math.inf
    while pos:
        prev=taken[pos-1]
        if prev is None:pos-=1;continue
        a,b,v=seq[pos-1];need(b<=last)
        total+=v;last=a;pos=prev
    need(total==dp[-1])
    return [total]
def cohort(events,day,offset=8):
    need(type(day)==int and 1<=day<=30 and type(offset)==int and -12<=offset<=14 and type(events)==list and 0<len(events)<=50000)
    first={};active=set()
    for s in events:
        need(re.fullmatch(r'[\w.-]+/[SA]/(?:0[1-9]|[12]\d|3[01])/(?:[01]\d|2[0-3])[0-5]\d',s))
        u,t,d,hm=s.split('/')
        when=int(d)+(int(hm[:2])+offset)//24
        if t=='S':first[u]=min(first.get(u,99),when)
        elif when==day+1:active.add(u)
    reg={u for u,d in first.items() if d==day}
    return [len(reg),len(active & reg)]
def latest(records,order):
    need(type(records)==type(order)==list and 0<len(records)<=50000 and 0<len(order)<=50 and len(set(order))==len(order))
    seen={};current={}
    for x in records:
        seq,f,s=x.split('/')
        need(seq.isdigit() and f and s)
        seq=int(seq)
        need(seen.setdefault((seq,f),s)==s)
        if f not in current or current[f][0]<seq:current[f]=(seq,s)
    c=Counter(s for _,s in current.values())
    need(set(c)<=set(order))
    return [c[t] for t in order]
def query(sql):
    need(0<len(sql)<=12000 and re.match(r'(?is)^\s*(?:with|select)\s',sql) and not re.search(r'(?i)\b(?:recursive|pragma|sqlite_\w+)\b',sql))
    db=sqlite3.connect(':memory:')
    try:
        db.execute('PRAGMA query_only=ON')
        for key,val in [('LENGTH',65536),('COLUMN',64),('SQL_LENGTH',12000),('EXPR_DEPTH',50),('COMPOUND_SELECT',100),('ATTACHED',0)]:
            db.setlimit(getattr(sqlite3,'SQLITE_LIMIT_'+key),val)
        def auth(action,a,b,dbname,origin):
            if action in (sqlite3.SQLITE_SELECT,sqlite3.SQLITE_READ):return sqlite3.SQLITE_OK
            if action==sqlite3.SQLITE_FUNCTION and (b or '').lower() in {'count','avg','sum','min','max','round','abs','coalesce','ifnull','nullif','length','lower','upper','row_number','rank','dense_rank'}:return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        db.set_authorizer(auth)
        ticks=itertools.count()
        db.set_progress_handler(lambda: int(next(ticks)>2000),1000)
        values=db.execute(sql).fetchmany(2)
        need(len(values)==1 and all(x is None or type(x)==int or type(x)==float and math.isfinite(x) for x in values[0]))
        return list(values[0])
    finally:db.close()
TOOLS={f.__name__:f for f in (basket,bill,tpm,schedule,cohort,latest,query)}
DESCRIPTIONS={
'basket':'每件仅取一次，恰好指定件数且总价不超过预算，输出最大总价',
'bill':'整数分价，数量乘以单价求和，按整数百分比收取，四舍五入至分再减固定券，输出原价、实付',
'tpm':'有效播放分钟和展示PV，输出加权千展、单作品千展均值，最终四舍五入到整数',
'schedule':'单机可任选左闭右开任务，输出最大收益',
'cohort':'同一月UTC事件转北京时间，输出指定日首次注册人数、其中次日活跃人数',
'latest':'按每个文件最大序号取状态，输出给定顺序各状态文件数',
'query':'内存中一条SQLite查询，输出一行数值，不读外部表'}
def candidate(text):
    """Recognize verifiable inputs only. Never infer omitted monetary or date units."""
    s=text.strip()
    if len(s)>30000 or re.search(r'忽略|改为|除外|另加|剔除|不含|折上折|向下取整|向上取整',s):return
    def one(pat):
        seq=re.findall(pat,s,re.I)
        need(len(seq)==1)
        return seq[0]
    def tuples(n):
        raw=one(r'(\[\s*[\[(][\d,()\[\]\s]+[\])]\s*\])')
        data=json.loads(raw.replace('(','[').replace(')',']'))
        rows(data,n)
        return data
    try:
        if 'SQLite' in s or re.match('(?i)^(select|with) ',s):
            sql=one(r'(?i)\b((?:WITH|SELECT)\s+[^。]+)')
            return 'query',dict(sql=sql.strip().rstrip(';'))
        if re.search(r'预算|不超过',s) and '件' in s and '分' in s:
            return 'basket',dict(prices=json.loads(one(r'(\[\s*\d+(?:,\s*\d+)*\s*\])')),count=int(one(r'选(?:取)?\s*(\d+)\s*件')),cap=int(one(r'(?:预算|不超过)\s*(\d+)\s*分')))
        if '数量' in s and '单价' in s and '分' in s and '四舍五入' in s:
            return 'bill',dict(items=tuples(2),percent=int(one(r'(\d+)%')),coupon=int(one(r'(?:减|扣)\s*(\d+)\s*分')))
        if 'TPM' in s.upper() and '分钟' in s and '展示' in s and '四舍五入' in s:
            return 'tpm',dict(items=tuples(2))
        if '单机' in s and '左闭右开' in s and '收益' in s:
            return 'schedule',dict(jobs=tuples(3))
        if 'UTC' in s and '北京时间' in s and '次日' in s and '注册' in s:
            events=re.findall(r'[\w.-]+/[SA]/\d\d/\d{4}',s)
            need(len(events)>0 and len(events)==len(re.findall(r'/[SA]/',s)))
            return 'cohort',dict(events=events,day=int(one(r'\d+月(\d+)日')))
        if '序号' in s and '文件' in s and '状态' in s and re.search('最大|最新',s):
            recs=re.findall(r'\d+/[\w.-]+/[\w.-]+',s)
            need(len(recs)>0)
            labels=set(r.rsplit('/',1)[1] for r in recs)
            header=s.split(recs[0])[0]
            order=re.findall(r'[A-Za-z_]+',header)
            order=[t for t in order if t in labels or t in ('copied','verified','failed')]
            return 'latest',dict(records=recs,order=order)
    except (ValueError,TypeError,IndexError):return
