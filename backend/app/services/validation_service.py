import sys
from app.shared.services import validation_service as _val_service
from app.shared.services.validation_service import *  # noqa: F401, F403

sys.modules[__name__] = _val_service
