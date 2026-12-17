"""Local Ekko profile enrollment. Never import a profile's code or edit a schedule."""
from pathlib import Path
import sys,os,re,time,json,hashlib,yaml,shutil,uuid,datetime
from profile_path import H,runtime,resolve
root=Path(__file__).resolve().parent
sys.path.insert(0,str(runtime()))
from gateway.control_socket import query_gateway_control,reload_gateway_plugins
key='qwen-auto-review'
backups=Path('F:/HermesData/backups/ekko-local-review')
legacy={'__init__.py':'35ba374bf55b5cf88f35bf1325d40ce80ee75877084375d4f24acc1cd1f1c404','plugin.yaml':'833ee67bb677c0f21962100fa57b9b30d55c126a0b95690674f06339e583686b'}
def sha(b):return hashlib.sha256(b).hexdigest()
def atom(p,old,new):
    if p.resolve()!=p:raise RuntimeError('path changed')
    t=p.with_name('.'+p.name+'.'+uuid.uuid4().hex)
    with t.open('xb') as f:f.write(new)
    shutil.copystat(p,t)
    if p.read_bytes()!=old:raise RuntimeError('concurrent edit')
    os.replace(t,p)
    if p.read_bytes()!=new:raise RuntimeError('verification failed')
def add_entry(data):
    text=data.decode('utf-8-sig')
    conf=yaml.safe_load(text) or {}
    opts=conf.setdefault('plugins',{})
    if key in (opts.get('disabled') or []):return None
    names=opts.setdefault('enabled',[])
    if not isinstance(names,list):raise ValueError('unrecognized enabled list')
    if key in names:return data
    names.append(key)
    nl='\r\n' if '\r\n' in text else '\n'
    nodes=yaml.compose(text)
    def lookup(n,k):
        return next((v for a,v in n.value if a.value==k),None) if n is not None else None
    obj=lookup(nodes,'plugins');entry=lookup(obj,'enabled')
    if entry is not None:
        a,b=entry.start_mark.index,entry.end_mark.index
        if entry.flow_style:
            text=text[:a]+json.dumps(names,ensure_ascii=False)+text[b:]
        else:
            ix=text.find('\n',entry.value[-1].end_mark.index)
            if ix<0:
                text+=nl
                ix=len(text)-1
            text=text[:ix+1]+(' '*entry.start_mark.column)+'- '+key+nl+text[ix+1:]
    elif obj is not None and not obj.flow_style:
        a=obj.start_mark.index
        ix=text.rfind('\n',0,a)+1
        text=text[:ix]+(' '*obj.start_mark.column)+'enabled: ['+key+']'+nl+text[ix:]
    elif obj is not None:
        text=text[:obj.start_mark.index]+json.dumps(opts,ensure_ascii=False)+text[obj.end_mark.index:]
    else:text+=nl+'plugins:'+nl+'  enabled: ['+key+']'+nl
    if yaml.safe_load(text)!=conf:raise ValueError('unexpected configuration drift')
    return (b'\xef\xbb\xbf' if data.startswith(b'\xef\xbb\xbf') else b'')+text.encode('utf8')
def brief(home):
    s=query_gateway_control(home,'status',timeout=4) or {}
    return {'pid':s.get('answering_pid'),'state':s.get('gateway_state'),'channels':{k:v.get('state') for k,v in s.get('platforms',{}).items()}}
def idle(h):
    info=query_gateway_control(h,'active-work',timeout=7)
    return info is not None and not info['active_agents'] and not info['active_work']
REQUIRED={'pre_llm_call','post_tool_call','transform_llm_output','transform_tool_result'}
def activated(res):
    for entry in res.get('activations',[]):
        if entry.get('name')!=key:continue
        now=entry.get('activated_now') or {}
        if REQUIRED<=set(now.get('hooks') or [])|set(now.get('gateway_transforms') or []):return True
    return False
def enable(name,force=False):
    h=resolve(name);cfg=h/'config.yaml';plugins=h/'plugins';dest=plugins/key
    if plugins.resolve()!=plugins or dest.resolve()!=dest:raise RuntimeError('non-local plugin path')
    before=cfg.read_bytes();after=add_entry(before)
    if after is None:return dict(profile=name,skip='disabled')
    target={f:(root/f).read_bytes() for f in legacy}
    if dest.exists():
        existing={f:(dest/f).read_bytes() for f in legacy}
        if any((dest/f).resolve()!=dest/f for f in legacy):raise RuntimeError('bad entry')
        previous={'__init__.py':'2410fcb52852bc02b97faa667cdf8f5b36750a9122ba1fddd853f778214f0844','plugin.yaml':'7c845e56bcf3538b874b86fb7f201b989394340fa1e7a6bb3212720efd386043'}
        if existing!=target and {f:sha(b) for f,b in existing.items()} not in (legacy,previous,{'__init__.py': '93b4b4f1f62b0fe5ebca76fb0159a564d1c324219e01a85a7bdf5c39e6a4a742', 'plugin.yaml': 'c91c166d9b05e8f92efc56fb83e91185119d530f94a2bb7ccc509d65789c19fe'},{'__init__.py': '93b4b4f1f62b0fe5ebca76fb0159a564d1c324219e01a85a7bdf5c39e6a4a742', 'plugin.yaml': '75bd4625aabfbc7a3aabdaee008ee33abd196e313090ede1430ff390de694210'}):raise RuntimeError('existing plugin edited')
        if existing==target and after==before and not force:return dict(profile=name,skip='already enabled')
    else:existing=None
    pre=brief(h)
    if pre['pid']:
        for i in range(14):
            if idle(h):break
            time.sleep(3)
        else:raise RuntimeError('gateway busy')
    folder=backups/(datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'-'+name)
    folder.mkdir(parents=True)
    shutil.copy2(cfg,folder/'config.yaml')
    if (folder/'config.yaml').read_bytes()!=before:raise RuntimeError('config changed')
    if existing is not None:
        for f,old in existing.items():
            (folder/f).write_bytes(old)
            if target[f]!=old:atom(dest/f,old,target[f])
    else:
        plugins.mkdir(exist_ok=True)
        tmp=plugins/('.review-'+uuid.uuid4().hex);tmp.mkdir()
        for f,x in target.items():(tmp/f).write_bytes(x)
        tmp.rename(dest)
    if after!=before:atom(cfg,before,after)
    if any((dest/f).read_bytes()!=x for f,x in target.items()):raise RuntimeError('plugin check')
    active=False;post=brief(h)
    if post['pid'] and idle(h):
        res=reload_gateway_plugins(h,timeout=30) or {}
        active=activated(res)
        post=brief(h)
    if cfg.read_bytes()!=after:raise RuntimeError('config changed during load')
    result=dict(profile=name,pre=pre,post=post,hook=active,backup=str(folder),config=sha(after),pid_unchanged=pre['pid']==post['pid'])
    (folder/'receipt.json').write_text(json.dumps(result,indent=1),'utf8')
    return result
if __name__=='__main__':
    for name in sys.argv[1:]:
        try:print(json.dumps(enable(name,force=True)),flush=True)
        except Exception as e:print(name,type(e).__name__,str(e)[:140] if isinstance(e,RuntimeError) else '',flush=True)
