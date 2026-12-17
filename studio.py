"""Only the supplied local direct session is accepted. Never read a chat log."""
import sys,os,json,re
from pathlib import Path
import review
from profile_path import resolve,H
def main():
    item=json.loads(sys.stdin.buffer.read(131072))
    name=item['profile']
    resolve(name)
    q=item['text']
    q,mode=review.prepare(q,item.get('history'))
    note,handled=review.augment(item['text'],item.get('history'),mode,name)
    fallback=dict(route='plan',answer=note) if note else None
    if handled or not mode:return fallback
    if mode=='operation':
        return dict(route='plan',answer=review.delivery.checklist(q)+("\n"+note if note else ""))
    if mode=='math':
        v=review.math_value(q)
        if v:return dict(route='checked',answer=v)
        mode='deep'
    try:r=review.assist(q,mode,name)
    except Exception:return fallback
    if r:
        data=review.present(item['text'],q,r,review.pack(r))
        data=review.render(item['text'],q,r,data)
        if (tail:=review.suffix(data)):data['_suffix']=tail
        if note:data["guidance"]=note
        return data
    return fallback
if __name__=='__main__':
    try:print(json.dumps(main(),ensure_ascii=False))
    except Exception:print('null')
