
from pathlib import Path
import importlib.util
ROOT=Path(r'F:\HermesData\scripts\ekko-local-review')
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
