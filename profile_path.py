
import json,re
from pathlib import Path
H=Path('F:/HermesData/.hermes')
def resolve(name):
    if not isinstance(name,str) or not re.fullmatch('[a-z0-9][a-z0-9_-]{0,63}',name):raise ValueError('invalid profile')
    p=H if name=='default' else H/'profiles'/name
    if p.resolve()!=p or (p/'config.yaml').resolve()!=p/'config.yaml' or not (p/'config.yaml').is_file() or (H/'profiles/.deleted'/name).exists():raise ValueError('unknown profile')
    return p
def runtime():
    r=Path('F:/HermesData/.hermes-web-ui/desktop-runtime')
    p=Path(json.loads((r/'active-version.json').read_bytes())['runtimeDirectory'])/'python'
    if not p.resolve().is_relative_to((r/'hermes').resolve()) or not (p/'venv/Scripts/python.exe').is_file():raise RuntimeError('runtime')
    return p
