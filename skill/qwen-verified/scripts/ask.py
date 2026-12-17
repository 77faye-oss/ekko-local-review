"""Use the same local implementation as the on-demand review hook for this skill."""
import runpy,sys,os
from pathlib import Path
folder=Path('F:/HermesData/scripts/ekko-local-review')
if folder.resolve()!=folder:raise RuntimeError('local review path changed')
os.environ['QWEN_REVIEW_NAME']='luwu'
sys.path.insert(0,str(folder))
runpy.run_path(str(folder/'ask.py'),run_name='__main__')
