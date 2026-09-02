"""配置加载: config.json + 环境变量覆盖."""
import json, os
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent

def _deep_merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out

class Config:
    def __init__(self, data: dict):
        self.data = data

    @classmethod
    def load(cls, path: str | None = None) -> "Config":
        cfg_path = Path(path) if path else Path(os.environ.get("DMT_CONFIG", _ROOT / "config.json"))
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        extra = os.environ.get("DMT_CONFIG_EXTRA")
        if extra:
            data = _deep_merge(data, json.loads(extra))
        return cls(data)

    def __getitem__(self, k: str):
        return self.data[k]

    def get(self, k: str, d=None):
        return self.data.get(k, d)

    def root(self) -> Path:
        return _ROOT

    def state_dir(self) -> Path:
        p = Path(self.data.get("state_dir", "data"))
        if not p.is_absolute():
            p = _ROOT / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    def resolve_path(self, p: str) -> Path:
        pp = Path(p)
        return pp if pp.is_absolute() else _ROOT / pp
