import sys
from app.agents.fundamental_analysis import agent as _agent
from app.agents.fundamental_analysis.agent import *  # noqa: F401, F403

# Re-assign module in sys.modules so monkeypatching and unit test patching directly target agent module
sys.modules[__name__] = _agent
