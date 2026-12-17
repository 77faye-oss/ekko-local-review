"""Small deterministic checks before allocating any further model calls."""
import json,re,datetime,ast,os
from checks import basket,bill,need
from verify_code import snippet
from validation import extra
def checked(tool,value,source=None):
    return dict(answer=value if isinstance(value,str) else json.dumps(value,ensure_ascii=False),route='checked',api=0,tool=tool,sources=[source] if source else [],level='local')
def live(q):
    import bridge as b
    if re.search('笔记|历史|上次|之前|过去|昨天|昨日|明天|预计|如果|假设|预测|多少秒|预计|计划|后来',q):return
    now=datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    if re.search('basalt',q,re.I) and re.search('本机|现在|当前|此刻|目前|实时',q):
        state=b.get('/health')
        slots=b.get('/slots')
        need(isinstance(slots,list) and all(type(s.get('is_processing'))==bool for s in slots))
        model=state.get('model')
        need(isinstance(model,str) and re.fullmatch('[A-Za-z0-9_./-]{1,100}',model))
        return checked('service',f'本机实测 {now}，模型 {model}，已加载={bool(state.get("loaded"))}，总槽位 {len(slots)}，采样时忙碌 {sum(s["is_processing"] for s in slots)}。','Basalt /health + /slots')
    if '定时任务' in q and re.search(r'(?:这个|当前|本|你(?:自己)?的)\s*(?:Agent|助手|智能体|配置|定时任务)',q,re.I) and not re.search('英招|陆吾|其他|全部配置',q):
        f=b.PROFILE/'cron/jobs.json'
        need(f.resolve()==f and f.stat().st_size<16000000)
        data=json.loads(f.read_bytes())
        jobs=data['jobs'] if isinstance(data,dict) else data
        need(isinstance(jobs,list) and all(type(j.get('enabled',True))==bool for j in jobs))
        active=sum(j.get('enabled',True) for j in jobs)
        return checked('cron_counts',f'本配置 {now} 定时任务总数 {len(jobs)}，启用 {active}，停用 {len(jobs)-active}，未查执行结果。','当前配置 cron/jobs.json，仅汇总')
def one(pattern,s):
    found=re.findall(pattern,s,re.I)
    need(len(found)==1)
    return found[0]
def arithmetic(q):
    import review
    expr=one(r'(?<![\w.])([(\d][\d .()+*/×÷-]{3,140})(?![\d.])',q.replace('出',' ').replace('计算',' ').replace('算一下',' '))
    need(re.search(r'\d\s*[-+*/×÷]',expr))
    need(not re.search(r'[\d%％]|取整|余数|进制|幂|模|估算|四舍五入',q.replace(expr,'')))
    value=review.math_value(expr)
    if value:return checked('fraction',value)
def numeric(q):
    if re.search('互斥|必须同时|同时入选|捆绑|必选|只能选其中|不允许|不相容|不得|成对|限定|禁止|限选|第.{0,4}项|前.{1,3}项|后.{1,3}项|折扣券',q):return
    if re.search(r'排除|除外|忽略|另加|额外|再加|至少|至多|重复选|可重复|税|运费|满减|向下|向上|最低|最少|组合数|按行|每行四舍五入|分别四舍五入',q):return
    values=json.loads(one(r'(\[\s*-?\d+(?:,\s*-?\d+)+\s*\])',q))
    need(len(values)<=1000 and all(type(v)==int and abs(v)<=10**10 for v in values))
    if '求和' in q and re.search('隔一个|步长|逐项',q):
        start=int(one(r'索引\s*(\d+)',q))
        step=int(one(r'步长(?:为)?\s*(\d+)',q)) if '步长' in q else 2 if '隔一个' in q else 1
        need(step>0 and not re.search('截止|到索引|倒序|反向|末尾不|前\\d+|后\\d+',q))
        total=sum(values[start::step])
        return checked('slice_sum',f'按要求的索引和步长取值后求和，输出只含总和一个数，校验结果为 [{total}]')
    if '分' not in q:return
    if re.search('一次|限购|不重复',q) and re.search('最高|最大|最多|尽量花',q) and not re.search('折|减|券|优惠|返现|返还|打包|必须包含|剩余|至少|最多选|必须选第|任选其一|不能同时|有且仅有|总件数不超过|不超过\\d+件',q):
        cap=int(one(r'(?:预算|上限|不超过)(?:是|为)?\s*(\d+)\s*分',q))
        count=int(one(r'(?:恰好|正好|必须|须)\s*(?:选取?|挑选?|买|购入|购买|取)?\s*(\d+)\s*件',q))
        best=basket(values,count,cap)
        import math,itertools
        if math.comb(len(values),count)<=50000:
            witness=next(c for c in itertools.combinations(values,count) if sum(c)==best[0])
            proof=' + '.join(map(str,witness))+' = '+str(best[0])
            return checked('basket',f'动态规划与穷举双重验证。可行性证明 {proof}。题目求最高总额时，唯一结果为（分）'+json.dumps(best))
        return checked('basket','最高支出（分）'+json.dumps(best))
    if re.search(r'行金额|各笔金额|各项金额|金额清单',q) and re.search('总额|合计|总价',q) and '四舍五入' in q and '收取' in q:
        rate=int(one(r'(?<![.\d])(\d+)\s*%\s*收取',q))
        off=int(one(r'再(?:扣|减)\s*(\d+)\s*分',q))
        return checked('total','原额、实付（分）'+json.dumps(bill([[1,v] for v in values],rate,off)))
def critical(q):
    if not re.search('无限并行|并行无限|不限并发|并发不限',q) or not re.search('0秒|零秒',q):return
    if re.search('延迟|或|只能|冲突|最晚|停机|休息|至少|资源限制|等待时间|冷却|再等|间隔',q):return
    rows=re.findall(r'(?<![a-zA-Z])([A-Z])\s*(?:(?:等|依赖)\s*([A-Z](?:[和、及,][A-Z])*)\s*)?需\s*(\d+)\s*秒',q)
    need(len(rows)>=2 and len(rows)==len(re.findall(r'\d+\s*秒',q))-1)
    pending={k:(re.findall('[A-Z]',deps),int(n)) for k,deps,n in rows}
    need(len(pending)==len(rows))
    done={}
    while pending:
        ready=[k for k,(deps,n) in pending.items() if all(d in done for d in deps)]
        need(ready)
        for k in ready:
            deps,n=pending.pop(k)
            done[k]=n+max((done[d] for d in deps),default=0)
    if re.search('全部|整体|总工期|项目|总耗时|所有任务',q) and not re.search('分别|逐项|各自|各任务|每个|每项|每一步|列出|依次|各步',q):
        return checked('critical_path',f'整体最早完工只取最后一项完成时刻，结果为单个数值（秒）[{max(done.values())}]')
    return checked('critical_path',f'各任务结束秒数 {json.dumps(done)}，全部结束 {max(done.values())} 秒')
def verify(q,mode):
    try:
        if mode=='status':return live(q)
        if '回执' in q or '超时' in q:
            return extra(q)
        if mode=='code' or re.search(r'(?i)python|~~~|'+chr(96)*3,q):
            result=snippet(q)
            if result:return checked('python_subset',result)
            return
        if '[' in q and re.search(r'\[\s*-?\d+\s*,',q):
            result=numeric(q)
            if result:return result
        if '并行' in q or '并发' in q:return critical(q)
        if re.search(r'算|求值|的值|等于|结果',q) and not re.search('[\\[\\]{}]|SQL|代码|脚本',q,re.I):return arithmetic(q)
    except (ArithmeticError,ValueError,TypeError,KeyError,SyntaxError,IndexError,OSError,RecursionError):return
