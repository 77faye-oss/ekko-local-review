"""Interactive, opt-in endpoint for local use and the Hermes skill."""
import argparse,sys,json,time,contextlib,io,os
from pathlib import Path
def main():
    parser=argparse.ArgumentParser(description='Agent本地复核。支持交互输入、UTF-8 标准输入以及纯文本文件。')
    parser.add_argument('question',nargs='?')
    parser.add_argument('--mode',choices=['auto','quick','standard','deep','vault','code','status','finite'],default='auto')
    parser.add_argument('--input',type=Path)
    parser.add_argument('--json',action='store_true')
    opts=parser.parse_args()
    if opts.input:
        file=opts.input.resolve(strict=True)
        if file.suffix.lower() not in ('.md','.txt') or file.stat().st_size>192000:parser.error('仅支持小于192 KB 的 Markdown 或 txt 文本')
        text=file.read_text('utf-8-sig')
    elif opts.question:text=opts.question
    elif not sys.stdin.isatty():text=sys.stdin.read(48001)
    else:text=None
    if opts.mode=='finite':
        if os.environ.get('QWEN_AUTO_CHILD')!='1' or not opts.json or not text or len(text)>10500:raise ValueError
        with contextlib.redirect_stdout(io.StringIO()):
            from formulate import run
            result=run(text)
        print(json.dumps(result or {},ensure_ascii=False))
        return
    # No Hermes or GPU startup for local arithmetic and the bounded interpreter.
    if os.environ.get('QWEN_AUTO_CHILD')=='1' and opts.json and text and len(text)<=12000 and opts.mode in ('deep','auto','code'):
        from reason import verify
        quick=verify(text,opts.mode)
        if quick:
            print(json.dumps(quick,ensure_ascii=False))
            return
    with contextlib.redirect_stdout(io.StringIO()):
        import bridge
        from enhance import run
        bridge.check()
    while True:
        q=input('本地复核 › ') if text is None else text
        if not q.strip() or q.strip() in ('/quit','/exit'):break
        started=time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            bridge.wait_free(1,25)
            result=run(q,opts.mode)
        result['seconds']=round(time.perf_counter()-started,2)
        if opts.json:print(json.dumps(result,ensure_ascii=False))
        else:
            print(result['answer'])
            if result.get('sources'):
                print('\n查阅的本机记录')
                for link in result['sources']:print('  '+link)
            path={'single':'单次推理','review':'按需复核','checked':'本地计算','vault':'本地检索','rejected':'校验未通过','unverified':'证据不足','no_evidence':'未找到记录'}.get(result['route'],'待查')
            if result.get('unconfirmed_tool'):path+='，计算工具未确认，请核对数字'
            print(f"\n{path}  {result.get('tool','')}  {result['seconds']} 秒",file=sys.stderr)
        if text is not None:break
if __name__=='__main__':
    try:main()
    except (KeyboardInterrupt,EOFError):pass
    except Exception as exc:
        print('本地复核未完成。请检查 8083、8748、Agent配置和运行时路径。错误类型 '+type(exc).__name__,file=sys.stderr)
        sys.exit(1)
