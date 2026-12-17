"""Annotate only explicit supersession and rejected proposals. No message persistence."""
import re
REPLACE=re.compile(r'^(?:更正|纠正|修正|订正|勘误|改正|撤回|取消|撤销|作废|重写)(?:一下|刚才的?|前面)?(?:上一|上面一|前一|上)(?:个|条|句|步|笔|次|项|轮|段)')
DECLINED=re.compile(r'(?:提议|拟|建议|提案|考虑|或许|打算|想).{1,100}(?:暂不|未批准|否决|没批准|不执行|不采纳|未确认|不接受|未同意|没决定|拒绝|取消|先不|不入账|搁置)')
def align(prev):
    rows=list(prev)
    notes=[]
    for i,s in enumerate(prev):
        if len(s)>160:continue
        if DECLINED.search(s) and not re.search('但已|改为|改成|实际|另行|此外|同时|最终通过|后来决定',s):
            rows[i]='[未采纳的提案，不计为实际变更] '+s
            notes.append(f'第{i+1}轮核对提案是否已被否决')
        if not i or not REPLACE.match(s):continue
        old=prev[i-1]
        if len(old)>120 or REPLACE.match(old):continue
        notes.append(f'第{i+1}轮修订第{i}轮，回到第{i}轮之前的状态再应用更正，不累加新旧值')
        # Group the two messages as a single revision. Do not silently substitute any entity.
        rows[i-1]='[存在紧随其后的更正，旧值仅用于识别对象，不直接生效] '+old
        rows[i]='[仅应用最终确认的改动，未涉及部分保持原状] '+s
    return rows,'。'.join(notes[-8:])

