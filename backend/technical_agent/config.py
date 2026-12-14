import json
from pathlib import Path
from functools import lru_cache
from .features import FEATURES

MODEL_DIR = Path(__file__).resolve().parent / 'model_v2'

@lru_cache(maxsize=1)
def load_config():
    with (MODEL_DIR / 'technical_config.json').open() as f:
        config = json.load(f)
    if config['features'] != FEATURES:
        raise ValueError('Training and live feature order mismatch')
    return config
