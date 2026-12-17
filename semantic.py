import json,subprocess,hashlib
from pathlib import Path
PY=Path(r'C:\Users\Administrator\AppData\Local\Programs\Python\Python311\python.exe')
WORKER=Path(__file__).resolve().with_name('dense.py')
def key(doc,h,text):
    return hashlib.sha256((doc+'\0'+h+'\0'+text).encode()).hexdigest()
def rows(lines):
    return {key(d,h,t):f'{title} {h} {t}'[:500] for d,title,i,t,h,tf in lines if not d.startswith('00-索引/')}
def launch(payload,build=False):
    p=subprocess.run([str(PY),'-I','-B','-X','utf8',str(WORKER)]+(['build'] if build else []),
        input=json.dumps(payload,ensure_ascii=False).encode(),capture_output=True,check=True,
        cwd=str(WORKER.parent),timeout=600 if build else 3,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return p.stdout
def scores(q,lines):
    try:return json.loads(launch(dict(q=q,rows=rows(lines))))
    except Exception:return {}
if __name__=='__main__':
    import knowledge
    print(launch(rows(knowledge.index()[0]),True).decode())
