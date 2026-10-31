"""Settings, saved to ~/.config/kunji/config.json."""
import json
import os

DEFAULTS = {
    "click_sound": False,
    "hover_typing": False,     # type by resting the pointer on a key (Windows "Hover over keys")
    "hover_delay_ms": 1000,
    "numpad": False,
    "fade_opacity": 0.55,
    "faded": False,
    "docked": False,
    "geometry": None,          # [x, y, w, h] where the keyboard was last left
    "theme": "dark",
}


def path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "kunji", "config.json")


def load():
    cfg = dict(DEFAULTS)
    try:
        with open(path()) as f:
            data = json.load(f)
        cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg):
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(p + ".tmp", p)
