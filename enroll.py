from provision import *
def discover():
    db=backups/'enrollment.json'
    known=json.loads(db.read_bytes()) if db.is_file() else {}
    names=['default']+[x.name for x in (H/'profiles').iterdir() if x.is_dir() and re.fullmatch('[a-z0-9][a-z0-9_-]{0,63}',x.name) and x.name!='default']
    report={}
    for name in names:
        try:
            h=resolve(name);stamp=str(h.stat().st_ino)
            # Check the installed plugin version too. Imports can reuse a directory.
            dest=h/'plugins'/key
            if known.get(name)==stamp:
                config=(h/'config.yaml').read_bytes()
                updated=add_entry(config)
                if updated is None:continue
                if updated==config and dest.resolve()==dest and all(
                    (dest/f).is_file() and (dest/f).resolve()==dest/f and
                    (dest/f).read_bytes()==(root/f).read_bytes() for f in legacy
                ):continue
            known.pop(name,None)
            r=enable(name)
            if r.get('skip')=='already enabled':
                # A prior install may have written the files while activation was deferred.
                if brief(h)['pid']:
                    if not idle(h) or not activated(reload_gateway_plugins(h,timeout=30) or {}):
                        report[name]='pending';continue
            elif r.get('post',{}).get('pid') and not r.get('hook'):
                report[name]='pending';continue
            known[name]=stamp
            report[name]=r.get('skip','installed')
        except Exception as e:report[name]=type(e).__name__
    backups.mkdir(parents=True,exist_ok=True)
    tmp=db.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(known),'utf8')
    os.replace(tmp,db)
    return report
if __name__=='__main__':print(json.dumps(discover()))
