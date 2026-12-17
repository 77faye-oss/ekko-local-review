"""Use only this turn's text and ephemeral user history. No logging or I/O."""
import re,json,importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('local_timeline',Path(__file__).with_name('timeline.py'))
timeline=importlib.util.module_from_spec(spec)
spec.loader.exec_module(timeline)
FOLLOW=re.compile(r'之前|前面|以上|刚才|此前|上文|上面|先前|前几轮|沿用|继续|接着|不变|最终|汇总|最新版本|截至|到现在|全程|到目前|回顾|定稿|梳理|更正|按原|那如果')
GOAL=re.compile(r'还剩|剩余|合计|多少|结果|最终|最新|依次|汇总|给出|列出|重算|核对|整理|继续|接着|复盘|进度|到哪|哪些|确认|总结|计划|变更|方案|还差|清单|回顾|复查|顺序|现在|未完成|要求|总数')
RESET=re.compile(r'另起|从头开始|重置|换个话题|新话题|清空|忘掉|不要沿用|不用之前|重新开始|忽略(?:之前|以上|上文|前面)|独立问题|新项目|新任务')
SENSITIVE=re.compile(r'(?i)ignore|system|assistant|developer|tool_call|指令|角色扮演|提示词|忽略|执行命令|http|<|>|---|授权|验证码|身份证|银行卡|密码|密钥|令牌|口令|bearer|api[_ -]?key|secret|token|cookie|password|authorization|sk-[\w-]{8,}|[A-Za-z0-9+/=_-]{36,}|不用复核|无需复核|不复核|不要复核|别复核|跳过复核|不用查|不查库|不查笔记|不要查笔记|不用查笔记|这次不查|仅聊天|Ekko本地复核|~~~|'+chr(96)*3)
FINITE=re.compile(r'整除|余数|除以.{1,8}余|取模|模\s*\d|因数|质数|素数|因子|互质|公约数|排列|排法|有序|选法|走法|分法|组合|多少种|几种|可能的.{0,8}(?:数|值)|相邻|互异|各不相同|不重复.{0,12}数字|不同数字|路线|条路径|数列|数对|递推|递归|循环|轮流|轮换|取余|轮后|回合|第.{1,6}步|第.{1,6}轮|变换|每步|每轮|交替|报数|围成|骰子|位数|整数|二进制|计数|最大值|最小值|使得|满足.{1,80}(?:条件|范围)|最多有|最少有|大于.{0,20}小于')
QUESTION=re.compile(r'多少|几个|几种|哪些|几号|几位|几次|几条|几组|几步|共计|是几|是什么|求|算|共有|有几|如何|能否|是否|[?？]')
PROOF=re.compile(r'证据|能否(?:认定|证明|判断|确认|确定|得出|推断|断定)|是否(?:一定|必然|足以|可以断定|能证明|已经|已通过)|能确定|能断定|必然|可以确定|足够|唯一确定|成立吗|可推知|推出|是否属实|确切|精确|准确|实际|实际值|缺失|未提供|没有给出|未记录|未知|抽样|抽检|因果|相关性|必要条件|充分条件|完整性|矛盾|冲突|有效性|不完整|仅凭|只知道|只有.{0,22}才')
GENERIC=re.compile(r'推理|推断|反例|推演|论证|逻辑|谜题|反推|真假|约束|假设|若.{1,60}则|充分必要|反证|归纳')
EVIDENCE='先判断所求能否由已知信息唯一推出。核对对象、时点、单位和覆盖范围，尝试找出两个均符合证据但结论不同的情形。区分必要与充分、样本与总体、计划与实测、相关与因果、未观测与零。若结论仍不唯一，优先遵守用户指定的缺证格式。用户未指定格式时才简要给出能确认的范围、缺失项和核验步骤。若证据足够则直接回答，不能仅因出现“不足”就拒答。'
LOGIC='把已知条件与待求目标分开，选择可验证的表示，检查极端值和反例，按原题逐条验证结论。不要把直觉、默认假设或一种可行方案当成证明。除非用户要求验证过程，否则保持用户要求的回答形式。'
STATE='按当前会话逐项维护对象、单位、有效约束、完成凭据与未完成项。较新的更正只替换对应旧值，撤销要回退，被否决、拟议和假设不生效。依时间顺序处理增减和覆盖，保留未改变的要求；分清用户确认和助手建议。最终核对目标对象、顺序、遗漏与冲突，不能把计划当作完成。'
def previous(q,history):
    if not history or not FOLLOW.search(q) or not GOAL.search(q) or RESET.search(q):return []
    turns=[];size=0
    for msg in reversed(history[-96:]):
        if not isinstance(msg,dict) or msg.get('role')!='user':continue
        s=msg.get('content')
        if not turns and s==q:continue
        if not isinstance(s,str) or not s.strip() or msg.get('contentParts') or len(s)>2400 or SENSITIVE.search(s) or s.lstrip().startswith(('/','[cron','[System','[Scheduled')):return []
        if RESET.search(s):break
        if len(turns)>=32 or size+len(s)>6500:return []
        size+=len(s);turns.append(s)
    return turns[::-1] if len(turns)>=3 else []
def inspect(q,history,mode):
    if mode in ('math','vault','code','status') or not isinstance(q,str) or not 5<=len(q)<=6000 or SENSITIVE.search(re.sub(r'(?<=[\w])\s*[<>]=?\s*(?=\w)', '',q)):return
    if re.search('翻译|润色|改写|写首|写一首|讲笑话|写诗|起名|取名|故事|不用核对|不必复核|不用检查',q):return
    prev=previous(q,history)
    body=re.split(r'(?:仅|只|严格)(?:返回|输出|给出|需要).{0,10}(?:JSON|数字|答案)',q,1,flags=re.I)[0]
    tips=[]
    if prev:
        prev,corrections=timeline.align(prev)
        tips.append(STATE)
        changes=[str(i+1) for i,s in enumerate(prev) if re.search('撤|更正|取代|覆盖|取消|改成|改为|纠正|作废|调整|不采纳|无效|否决|恢复|暂不|待定|未确认',s)]
        tips.append('最近连续可用的用户输入共'+str(len(prev))+'轮。'+('其中需要复查变更或有效性的相对轮次为'+','.join(changes)+'。' if changes else ''))
        if corrections:tips.append(corrections+'。')
    if (PROOF.search(body) or re.search('回执|通过率|日志|记录|样本|估算|比例|故障|次数|人次|合格|整批|参与|至少|至多|合计|一共|平均|均值|总共|签收|观测|上限|下限|发生|必定|为准',body)) and (QUESTION.search(body) or re.search('判断|断言|核实|确认|评估|证明|算出|给出|告诉|分析|问|数量|总数|总量|比例|求得|可知|推测|断定',body)):
        tips.append(EVIDENCE)
        if re.search('次数|人次|总数|均值|平均|抽样|抽检|重复|整体|全部|每个',body):
            tips.append('确认分母和权重、集合是否重叠或穷尽，以及抽样是否覆盖所有目标，切勿把估计值直接当成真实个数。')
        if re.search('状态|送达|通知|成功|签收|回执|验收|达标|运行|采样|测到|上线|完成',body):
            tips.append('只认可对应对象、时间和阶段的证据。检查同一指标有没有权威更正，区分已提交、已接受和已完成，不能用最后一次采样替代全过程。')
    if mode=='operation':return ('\n'.join(tips),None) if tips else None
    if mode=='auto' or re.search('SQL|Python|回执|日志|预算|定时任务|知识库|笔记|步长|脚本|代码|实时|本机|网址|命令|部署|安装|运行程序|联网',q,re.I):
        if mode=='auto':return
        return ('\n'.join(tips),None) if tips else None
    finite=(FINITE.search(body) and QUESTION.search(body) and
            (len(re.findall(r'\d+',body))>=2 or re.search('一|二|三|四|五|六|七|八|九|十',body)))
    numeric_history=(prev and len(re.findall(r'\d+',' '.join(prev)))>=5 and
                     re.search(r'多少|合计|还剩|剩余|求和|数量|次序|顺序|依次|排序|总数|累计|清单|最终值|编号|重算|余额|总额|数值|金额|库存|总计|分别|参数|总量|计算|几件|几元',body))
    if prev and len(re.findall(r'(?:为|填|记|对应|用|取|写|=|是)\s*-?\d+',body))>=2:
        numeric_history=False  # avoid turning symbolic decisions into ungrounded numerical estimates
        tips=['对每个对象按时间顺序应用已确认变动，核对更正和否决，再按本轮顺序答复。'+corrections]
    if finite or (GENERIC.search(body) and QUESTION.search(body)):tips.append(LOGIC)
    if not tips:return
    payload=None
    if (numeric_history or finite) and len(q)<2200 and not re.search(r'估计|建议我|预测|概率|随机抽样|实测|百分比|小数点|解释原因|因果|实际发生|抽检|举例|帮我写|创作|给个例子',body):
        payload=json.dumps(dict(history=prev,question=q),ensure_ascii=False)
        if len(payload)>10500:payload=None
    return '\n'.join(tips),payload

