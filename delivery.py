"""Review presentation, scoped correction and tool evidence. No filesystem or network access."""
import json,re,time,threading
from collections import OrderedDict
STRICT=re.compile(r'(?:仅(?:返回|输出)|只(?:输出|返回)|严格(?:输出|返回))\s*(?:一个)?\s*JSON\s*数组',re.I)
COMPLEX=re.compile(r'分解任务|拆解任务|分步骤|分阶段|先.{1,120}(?:再|然后|最后)|多步|复杂任务|执行后(?:检查|验证|核对)|修复.{0,64}(?:验证|测试|复测)|修改.{0,64}(?:验证|测试|复测)|(?:部署|安装|迁移|优化).{0,64}(?:验证|验收|回归|测试)',re.S)
OP=re.compile(r'排查|安装|修复|修改|测试|验证|迁移|备份|部署|复测|处理故障|执行命令|运行脚本|回滚|验收|编译|构建|优化')
def action(q):
    return isinstance(q,str) and bool(COMPLEX.search(q) and OP.search(q) and not re.search('计划ID|实际回执|JSON|~~~|'+chr(96)*3+'|仅分析|给出方案|只讨论|仅输出|只输出|只返回|不要执行|无需执行|查笔记|知识库|Obsidian|只需解释|请解释',q,re.I))
def milestones(q):
    """Only fixed labels enter a prompt. Never promote raw input into instructions."""
    mapping=[
        ('检查|排查|定位|分析|确认现状','定位问题并记录基线','复现条件和当前状态'),
        ('备份|快照','确认恢复点','备份存在且可读'),
        ('修改|修复|调整|优化|升级|安装','核对拟改范围和变更','变更差异或版本'),
        ('构建|编译|打包','核对构建','退出码与产物'),
        ('迁移|导入|同步|归档','核对数据处理','源与目标对账'),
        ('启动|部署|重载','核对服务状态','实际接口响应'),
        ('回归|复测|测试','检查测试','实际运行、通过与失败数'),
        ('验证|验收|核对','核对验收标准','对应回执或缺失证据'),
        ('总结|汇报|报告','汇总结果','清楚区分已完成和待核验项')]
    items=[]
    for clause in re.split(r'然后|接着|最后|之后|再|[，。；\n]',q[:2000]):
        if re.search(r'禁止|不改|不用|不能|不要|无需|避免|不影响|不允许|不重启',clause):continue
        hits=[]
        for pat,label,criterion in mapping:
            m=re.search(pat,clause)
            if m:hits.append((m.start(),label,criterion))
        for _,label,criterion in sorted(hits):
            if not items or items[-1][0]!=label:items.append((label,criterion))
    return items[:7]
def checklist(q):
    steps=['确认请求范围、现状和完成标准，记录原始状态']
    work=milestones(q)
    if len(work)>1:
        steps.append('按原题限定的先后和依赖核查。若前提未满足，暂停依赖项。'+' → '.join(f'{label}（{criterion}）' for label,criterion in work))
    if re.search('备份|恢复|迁移|升级|安装|修复|修改|部署|回滚',q):
        steps+=['先确认依赖和恢复点，只做已授权的最小变更']
    if re.search('数据|对账|导入|迁移|同步|备份|归档',q):
        steps+=['核对来源和目标的记录数、缺失项及抽样内容，保留原件']
    if re.search('服务|接口|部署|安装|启动|网关',q):
        steps+=['区分进程存活、接口健康和实际功能调用，分别核验']
    if re.search('代码|脚本|程序|修复|编译|构建',q):
        steps+=['复现问题，做针对性测试，并核对未修改路径的回归结果']
    steps+=['按依赖顺序执行。非零退出、工具报错或缺回执时，定位首个失败步骤并只读复查。禁止盲目重放有副作用的操作',
            '最后按验收条件核对真实工具回执。没有证据的标为未验证，区分已执行和已成功']
    return '本轮检查清单，仅在原有权限内使用，不增加执行授权。\n'+'\n'.join(str(i)+'. '+s for i,s in enumerate(steps,1))
def numeric(v):
    return type(v)==list and 0<len(v)<=100 and all(type(x)==int and x.bit_length()<=192 for x in v)
def print_only(outside):
    # Unknown operations or transformations must leave the model's answer untouched.
    task=re.sub(r'[\s，。！？,.:：?、]+','',outside)
    task=re.sub(r'Python|请|麻烦|帮我|核对|检查|这段|下列|下面|代码|程序|脚本|运行时|运行|会|的|什么|是|结果|值|实际|内容|输出|打印|给出|返回|仅|只|严格|一个|JSON|数组|按照|按|题目|顺序|列|给|数字|数值|信息不足|缺少依据|则|时|空|不附说明|不要解释','',task,flags=re.I)
    return not task
def present(original,q,r,data):
    if not isinstance(data,dict):return data
    copy=dict(data)
    strict=bool(STRICT.search(original))
    if strict:copy['format']='array'
    if r['route']!='checked':return copy
    tool=r.get('tool')
    value=r.get('verified')
    fields=r.get('fields')
    proof=r.get('method')
    allow=False
    unsafe=re.search(r'不包括|除外|至少|至多|互斥|必须同时|必选|冲突|分别列出|组合数|方案数|有多少种|所有可能|反序|倒序|排除|指定|另加|除去|不能选|税|运费|折上折|同时入选|忽略前|排第一|不计|只看|不超过.{0,6}件|从1开始编号|相反|解释|调试|改写|修改|替换|写入|发送|上传|删除|下载|保存|运行命令|执行命令',q)
    if not numeric(value):
        text=r['answer']
        if tool=='python_subset':
            try:
                val=json.loads(text)
                value=[val] if type(val)==int else val
            except Exception:return copy
            proof='受限整数解释器按代码顺序求得实际打印值'
            outside=re.sub(r'(?s)(?:~~~|'+chr(96)*3+r').*?(?:~~~|'+chr(96)*3+r')','',original)
            allow=print_only(outside) and bool(re.search('打印|输出什么|输出结果',outside))
            if not allow:return copy
        elif tool in ('basket','fraction','critical_path','slice_sum','total','query'):
            m=re.search(r'(\[[\d\s,\-]+\]|^-?\d+)$',text)
            if not m:return copy
            v=json.loads(m[1])
            value=[v] if type(v)==int else v
            proof=copy.get('scope','按原题计算')
            if tool=='basket':
                fields=['最高总支出（分）']
                proof='动态规划和枚举校验' if '双重验证' in text else proof
            if tool=='critical_path':fields=['整组全部做完的最早时刻（秒）']
            if tool=='slice_sum':fields=['按索引取值后的总和']
            if tool=='total':fields=['原额（分）','实付（分）']
        else:return copy
    elif tool=='receipts':
        allow=bool('计划ID' in original and '依次' in original and '末次' in original and '忽略计划外' in original)
    elif tool=='latest':
        allow=bool(re.search('每个文件.{0,10}最大序号.{0,6}状态',original) and '统计文件数' in original
                   and not re.search('只算|过滤|最早|前缀|后缀|之后|之前|仅统计|仅限|区间|范围内|除了|排在|不算|不要|忽略',original))
    if not numeric(value):return copy
    if tool in ('latest','receipts') and re.search('合并|剔除|至少|至多|之外|超过|少于|大于|小于|倒数|时间窗|起始|按比例|追加|跟踪|分别计算|拆成|忽略掉|不含|限定|前\\d+|后\\d+|只统计|正则|换序|筛选|修改|重新定义|标签|归为|不再|不统计|改成|仅算|白名单|黑名单|跳过',original):return copy
    if fields and len(fields)==len(value):copy['fields']=fields
    if proof:copy['check']=proof
    if strict:
        copy['numbers']=value
        if allow and not unsafe and original==q and '不输出' not in original:
            copy['direct']=True
    return copy
def suffix(data):
    if data.get('format')!='array':return ''
    if numeric(data.get('numbers')):
        s=json.dumps(data['numbers'],separators=(',',':'))
        return '\n交付前核对原题的范围、单位和顺序。若口径相符，直接使用已计算的结果 '+s+'，只保留这 '+str(len(data['numbers']))+' 个数，不展开中间项。冲突时以原题为准。只输出裸 JSON 数组。'
    return '\n严格保留用户的数组格式，最终只输出裸 JSON 数组，省略代码围栏和附加文字。'
def repair(answer,data):
    if not data or data.get('format')!='array' or not isinstance(answer,str) or len(answer)>3000:return
    # Do not replace prose, refusals, caveats, tool errors, or answers in another format.
    s=answer.strip()
    fence=re.fullmatch(chr(96)*3+r'(?:json)?\s*(\[[^\[\]]*\])\s*'+chr(96)*3,s,re.I)
    if fence:s=fence[1]
    if not re.fullmatch(r'\[\s*(?:-?\d+(?:\.\d+)?(?:\s*,\s*-?\d+(?:\.\d+)?)*)?\s*\]',s):return
    try:values=json.loads(s)
    except ValueError:return
    if data.get('direct') and numeric(data.get('numbers')) and numeric(values) and values!=data['numbers']:
        return json.dumps(data['numbers'],separators=(',',':'))
    if fence:return s
def failed(kw):
    if kw.get('status')=='error':return True
    obj=kw.get('result')
    if isinstance(obj,str) and len(obj)<64000:
        try:obj=json.loads(obj)
        except ValueError:return False
    if not isinstance(obj,dict):return False
    return bool(obj.get('error') or obj.get('success') is False or obj.get('ok') is False or
        any(type(obj.get(k))==int and obj[k]!=0 for k in ('exit_code','exitCode','returncode')) or
        str(obj.get('status','')).lower() in ('failed','error','timeout','denied','cancelled'))
class Turns:
    """Bounded metadata only. Never store original messages, tool output or files."""
    def __init__(self):
        self.entries=OrderedDict()
        self.lock=threading.Lock()
    def key(self,profile,kw):
        sid,tid=kw.get('session_id'),kw.get('turn_id')
        if not sid or not tid or len(str(sid))+len(str(tid))>512:return
        return profile,str(sid),str(tid)
    def begin(self,profile,kw,data=None,task=False):
        k=self.key(profile,kw)
        if not k:return
        now=time.monotonic()
        with self.lock:
            self.entries.pop(k,None)
            while self.entries and (len(self.entries)>=128 or next(iter(self.entries.values()))['until']<now):
                self.entries.popitem(last=False)
            if task or (data and data.get('format')=='array'):
                meta={i:data[i] for i in ('format','direct','numbers') if i in (data or {})}
                self.entries[k]=dict(until=now+600,meta=meta,task=task,tools=0,issues=0,write=False,verified=False,failed_tests=set(),
                                     needs_test=bool(task and re.search(r'运行测试|回归测试|跑测试|单元测试|跑一遍测试',kw.get('user_message',''))))
    def nudge(self,profile,**kw):
        """Preserve original machine fields. Give a failure hint only on an opted-in action."""
        try:
            if kw.get('tool_name') not in ('terminal','run_tests'):return
            with self.lock:
                st=self.entries.get(self.key(profile,kw))
                if not st or not st['task'] or st['until']<time.monotonic():return
            raw=kw.get('result')
            if not isinstance(raw,str) or len(raw)>64000 or not failed(kw):return
            obj=json.loads(raw)
            if type(obj)!=dict or 'review_hint' in obj:return
            obj['review_hint']='本步骤有失败信号。先检查退出状态和输出，修正依赖此步骤的结论。只读核验，勿自动重放有副作用的操作。无法核实就说明未完成。'
            return json.dumps(obj,ensure_ascii=False,allow_nan=False)
        except Exception:return
    def tool(self,profile,**kw):
        try:
            k=self.key(profile,kw)
            with self.lock:
                state=self.entries.get(k)
                if not state or time.monotonic()>state['until']:return
                state['tools']+=1
                if not state['task']:return
                bad=failed(kw)
                name=kw.get('tool_name')
                args=kw.get('args') or {}
                cmd=str(args.get('command',''))[:4000]
                test=name=='run_tests' or (name=='terminal' and re.match(r'^\s*(?:python(?:3)?(?:\.exe)?\s+-m\s+)?(?:pytest|unittest|go test|cargo test|npm test|py_compile)\b',cmd))
                if bad and test and len(state['failed_tests'])<24:state['failed_tests'].add(hash((cmd,str(args.get('workdir','')))))
                elif bad:state['issues']+=1
                if name in ('write_file','patch','edit_file','apply_patch') and not bad:
                    state['write']=True
                    state['verified']=False
                if test and not bad:
                    rc=kw.get('result')
                    if isinstance(rc,str) and len(rc)<64000:rc=json.loads(rc)
                    if isinstance(rc,dict) and (rc.get('success') is True or rc.get('exit_code')==0):
                        state['failed_tests'].discard(hash((cmd,str(args.get('workdir','')))))
                        state['verified']=True
        except Exception:return
    def finish(self,profile,**kw):
        try:
            with self.lock:state=self.entries.pop(self.key(profile,kw),None)
            if not state or state['until']<time.monotonic():return
            answer=kw.get('response_text')
            if not isinstance(answer,str):return
            if state['task']:
                if not re.search('全部成功|都成功|均已完成|验证通过|测试通过|全部通过|已验证|已修复|已部署|已完成|已经完成|全部完成|全部已完成|已成功',answer):return
                if re.search('未验证|未通过|有失败|不确定|尚未|失败|待验证|未执行|未能|未确认|待复验',answer):return
                if state['issues'] or state['failed_tests']:note='本轮有工具返回失败信号。请以最终复查结果为准，不能仅凭前面的完成说明认定全部成功。'
                elif not state['tools']:note='本轮没有可核对的工具回执，执行结果尚未验证。'
                elif state['write'] and not state['verified']:note='本轮记录到文件变更，未识别到后续测试通过的回执。'
                elif state['needs_test'] and not state['verified']:note='未识别到所要求测试的成功回执。'
                else:return
                return answer+'\n\n核验提示，'+note
            if not state['tools']:return repair(answer,state['meta'])
        except Exception:return
