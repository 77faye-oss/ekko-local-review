"""把 ekko-local-review 导出包装到另一台 Windows 电脑。

用法:
    python install.py --shared D:\\ekko-local-review [--hermes F:\\HermesData\\.hermes]
                      [--webui F:\\HermesData\\.hermes-web-ui] [--vault D:\\HermesData\\Obsidian Vault]
                      [--profiles luwu,yingzhao] [--dry-run]

做四件事:
  1. 改写共享实现里的硬编码路径（shared / hermes / webui / vault / python311）
  2. 在每个 profile 生成 qwen-auto-review 插件垫片（__init__.py + plugin.yaml）
  3. 在 config.yaml 的 plugins.enabled 里注册 qwen-auto-review
  4. 网关空闲时热加载四个钩子，打印回执
"""
import argparse, json, re, shutil, sys, time, uuid, zipfile
from pathlib import Path

SHIM = r'''
from pathlib import Path
import importlib.util
ROOT=Path(r'{shared}')
spec=importlib.util.spec_from_file_location('ekko_local_review',ROOT/'review.py')
review=importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)
def register(ctx):
    from hermes_constants import get_hermes_home
    home=Path(get_hermes_home()).resolve()
    profile='default' if home==review.profile_path.H else home.name
    if review.profile_path.resolve(profile)!=home:return
    def hook(**kwargs):
        from gateway.session_context import get_session_env
        if get_session_env('HERMES_SESSION_PROFILE','') not in ('',profile):return
        return review.hook(profile,**kwargs)
    def after_tool(**kwargs):
        return review.turns.tool(profile,**kwargs)
    def finish(**kwargs):
        return review.turns.finish(profile,**kwargs)
    def nudge(**kwargs):
        return review.turns.nudge(profile,**kwargs)
    ctx.register_hook('pre_llm_call',hook)
    ctx.register_hook('post_tool_call',after_tool)
    ctx.register_hook('transform_tool_result',nudge)
    ctx.register_hook('transform_llm_output',finish)
'''

PLUGIN_YAML = """name: qwen-auto-review
manifest_version: 2
version: 4.0.0
api_version: 1
description: 本机 Agent 按需复核，主模型保持不变。
provides_hooks: [pre_llm_call, post_tool_call, transform_tool_result, transform_llm_output]
provides_tools: []
"""


def find_self():
    """返回导出包里的 ekko-local-review 源目录（脚本旁或解压目录）。"""
    here = Path(__file__).resolve().parent
    for cand in (here / 'ekko-local-review', here):
        if (cand / 'review.py').is_file():
            return cand
    raise SystemExit('找不到 ekko-local-review/review.py，请把 install.py 放在导出包根目录')


def rewrite(text, mapping):
    for old, new in mapping.items():
        text = text.replace(old, new)
    return text


def patch_shared(shared: Path, hermes: Path, webui: Path, vault: Path, py311: str, dry: bool):
    shared_s = shared.as_posix()
    changes = {}
    py_files = ['__init__.py', 'profile_path.py', 'provision.py', 'bridge.py', 'semantic.py']
    for name in py_files:
        p = shared / name
        if not p.is_file():
            continue
        text = p.read_text('utf-8')
        before = text
        text = rewrite(text, {
            r'F:\HermesData\scripts\ekko-local-review': str(shared),
            'F:/HermesData/scripts/ekko-local-review': shared_s,
            'F:/HermesData/.hermes': hermes.as_posix(),
            'F:/HermesData/.hermes-web-ui': webui.as_posix(),
            'F:/HermesData/backups/ekko-local-review': (shared.parent / 'backups' / 'ekko-local-review').as_posix(),
            r'D:\HermesData\Obsidian Vault': str(vault),
            'D:/HermesData/Obsidian Vault': vault.as_posix(),
            r'C:\Users\Administrator\AppData\Local\Programs\Python\Python311\python.exe': py311,
        })
        if text != before:
            changes[name] = True
            if not dry:
                p.write_text(text, 'utf-8')
    # studio/server.mjs 与 studio/plugin.json 里的路径
    for name in ('studio/server.mjs',):
        p = shared / name
        if not p.is_file():
            continue
        text = p.read_text('utf-8')
        before = text
        text = rewrite(text, {
            'F:/HermesData/scripts/ekko-local-review': shared_s,
            'F:/HermesData/.hermes-web-ui': webui.as_posix(),
        })
        if text != before:
            changes[name] = True
            if not dry:
                p.write_text(text, 'utf-8')
    # qwen-verified 技能里的 folder 路径
    for root in (shared.parent, hermes, Path(__file__).resolve().parent):
        skill = root / 'qwen-verified' / 'scripts' / 'ask.py'
        if skill.is_file():
            text = skill.read_text('utf-8')
            before = text
            text = text.replace("'F:/HermesData/scripts/ekko-local-review'", "'" + shared_s + "'")
            if text != before:
                changes['qwen-verified/scripts/ask.py'] = True
                if not dry:
                    skill.write_text(text, 'utf-8')
            break
    return changes


def register_plugin(home: Path, key='qwen-auto-review'):
    """在 config.yaml 的 plugins.enabled 追加 key（幂等，保留 BOM 与换行风格）。"""
    import yaml
    cfg = home / 'config.yaml'
    if not cfg.is_file():
        return 'no-config'
    data = cfg.read_bytes()
    text = data.decode('utf-8-sig')
    conf = yaml.safe_load(text) or {}
    opts = conf.setdefault('plugins', {})
    if key in (opts.get('disabled') or []):
        return 'disabled'
    names = opts.setdefault('enabled', [])
    if not isinstance(names, list):
        return 'bad-enabled'
    if key in names:
        return 'already-enabled'
    names.append(key)
    nl = '\r\n' if '\r\n' in text else '\n'
    nodes = yaml.compose(text)

    def lookup(n, k):
        return next((v for a, v in n.value if a.value == k), None) if n is not None else None

    obj = lookup(nodes, 'plugins')
    entry = lookup(obj, 'enabled')
    if entry is not None:
        a, b = entry.start_mark.index, entry.end_mark.index
        if entry.flow_style:
            text = text[:a] + json.dumps(names, ensure_ascii=False) + text[b:]
        else:
            ix = text.find('\n', entry.value[-1].end_mark.index)
            if ix < 0:
                text += nl
                ix = len(text) - 1
            text = text[:ix + 1] + (' ' * entry.start_mark.column) + '- ' + key + nl + text[ix + 1:]
    elif obj is not None and not obj.flow_style:
        a = obj.start_mark.index
        ix = text.rfind('\n', 0, a) + 1
        text = text[:ix] + (' ' * obj.start_mark.column) + 'enabled: [' + key + ']' + nl + text[ix:]
    else:
        text += nl + 'plugins:' + nl + '  enabled: [' + key + ']' + nl
    if yaml.safe_load(text) != conf:
        return 'drift'
    out = (b'\xef\xbb\xbf' if data.startswith(b'\xef\xbb\xbf') else b'') + text.encode('utf8')
    tmp = cfg.with_name('.' + cfg.name + '.' + uuid.uuid4().hex)
    tmp.write_bytes(out)
    shutil.copystat(cfg, tmp)
    import os
    os.replace(tmp, cfg)
    return 'registered'


def install_shims(shared: Path, homes: list, dry: bool):
    results = {}
    for home in homes:
        dest = home / 'plugins' / 'qwen-auto-review'
        if dry:
            results[home.name] = 'dry-run'
            continue
        dest.mkdir(parents=True, exist_ok=True)
        (dest / '__init__.py').write_text(SHIM.format(shared=str(shared)), 'utf-8')
        (dest / 'plugin.yaml').write_text(PLUGIN_YAML, 'utf-8')
        results[home.name] = str(dest)
    return results


def hot_reload(home: Path, timeout=30):
    """网关空闲时热加载插件；失败不阻塞，打印提示即可。"""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from profile_path import runtime
        sys.path.insert(0, str(runtime()))
        from gateway.control_socket import query_gateway_control, reload_gateway_plugins
        info = query_gateway_control(home, 'active-work', timeout=7) or {}
        if info.get('active_agents') or info.get('active_work'):
            return 'gateway-busy(下次空闲自动加载)'
        res = reload_gateway_plugins(home, timeout=timeout) or {}
        for entry in res.get('activations', []):
            if entry.get('name') != 'qwen-auto-review':
                continue
            now = entry.get('activated_now') or {}
            hooks = set(now.get('hooks') or []) | set(now.get('gateway_transforms') or [])
            need = {'pre_llm_call', 'post_tool_call', 'transform_llm_output', 'transform_tool_result'}
            return 'activated' if need <= hooks else 'partial:' + ','.join(sorted(need - hooks))
        return 'no-activation'
    except Exception as exc:
        return 'reload-skipped(' + type(exc).__name__ + ')'


def main():
    ap = argparse.ArgumentParser(description='安装本地复核插件到本机 Hermes/Ekko')
    ap.add_argument('--shared', required=True, help='ekko-local-review 共享实现目录')
    ap.add_argument('--hermes', default=r'F:\HermesData\.hermes', help='Hermes 家目录')
    ap.add_argument('--webui', default=r'F:\HermesData\.hermes-web-ui', help='Ekko Web UI 数据目录')
    ap.add_argument('--vault', default=r'D:\HermesData\Obsidian Vault', help='Obsidian 笔记库')
    ap.add_argument('--py311', default=r'C:\Users\Administrator\AppData\Local\Programs\Python\Python311\python.exe',
                    help='向量 worker 用的 Python 3.11（需 numpy/onnxruntime/tokenizers）')
    ap.add_argument('--profiles', default='', help='额外 profile 名，逗号分隔（default 与已存在目录自动包含）')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    shared = Path(args.shared).resolve()
    hermes = Path(args.hermes).resolve()
    webui = Path(args.webui).resolve()
    vault = Path(args.vault).resolve()

    homes = []
    seen = set()
    def add(home, label):
        key = str(home).lower()
        if key in seen:
            return
        seen.add(key)
        homes.append((home, label))
    default_name = hermes.name if re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', hermes.name) else 'default'
    add(hermes, default_name)
    prof_dir = hermes / 'profiles'
    if prof_dir.is_dir():
        for d in sorted(prof_dir.iterdir()):
            if d.is_dir() and re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', d.name):
                add(d, d.name)
    for extra in filter(None, (x.strip() for x in args.profiles.split(','))):
        p = hermes / 'profiles' / extra
        if p.is_dir():
            add(p, extra)

    print('共享实现:', shared)
    print('profiles :', ', '.join(label for _, label in homes))

    changes = patch_shared(shared, hermes, webui, vault, args.py311, args.dry_run)
    print('改写文件 :', ', '.join(changes) or '（无需改写）')

    shims = install_shims(shared, [h for h, _ in homes], args.dry_run)
    for name, where in shims.items():
        print('垫片     :', name, '->', where)

    for home, label in homes:
        state = register_plugin(home)
        if state in ('registered', 'already-enabled'):
            print('注册     :', label, state)
            if not args.dry_run:
                print('热加载   :', label, hot_reload(home))
        else:
            print('注册     :', label, state)

    if not args.dry_run:
        print('\n完成。验证: python "%s\\ask.py" --json --mode auto --input 问题.txt' % shared)


if __name__ == '__main__':
    main()
