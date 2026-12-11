import sys
from app.shared.services import stock_data_service as _stock_data_service
from app.shared.services.stock_data_service import *  # noqa: F401, F403

sys.modules[__name__] = _stock_data_service
