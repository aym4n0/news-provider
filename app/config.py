from pathlib import Path
import yaml

_ROOT = Path(__file__).parent.parent
_CONFIG_PATH = _ROOT / "config" / "config.yaml"
_SECRETS_PATH = _ROOT / "config" / "secrets.yaml"


def _load() -> dict:
    with open(_CONFIG_PATH) as f:
        cfg = yaml.safe_load(f)
    if _SECRETS_PATH.exists():
        with open(_SECRETS_PATH) as f:
            secrets = yaml.safe_load(f)
        cfg["secrets"] = secrets
    return cfg


config = _load()
