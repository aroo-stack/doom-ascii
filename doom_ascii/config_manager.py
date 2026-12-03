"""Configuration persistence for Doom ASCII."""

import json
import os


CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".doom_ascii_config.json")

DEFAULTS = {
    "resolution": {"cols": 100, "rows": 40},
    "difficulty": 1,  # 0=ITYTD, 1=HMP, 2=UV
    "mouse_sensitivity": 0.075,
    "character": "marine",
    "keybinds": {
        "forward": "w",
        "backward": "s",
        "strafe_left": "a",
        "strafe_right": "d",
        "turn_left": "left",
        "turn_right": "right",
        "shoot": " ",
        "interact": "f",
        "minimap": "m",
        "automap": "tab",
        "save": "f5",
        "load": "f9",
        "restart": "r",
        "weapon_1": "1",
        "weapon_2": "2",
        "weapon_3": "3",
    },
    "volume": 1.0,
    "show_fps": False,
}


class ConfigManager:
    def __init__(self):
        self.config = DEFAULTS.copy()
        self.load()

    def load(self):
        try:
            if os.path.exists(CONFIG_PATH):
                with open(CONFIG_PATH, "r") as f:
                    loaded = json.load(f)
                self._merge(loaded)
        except Exception:
            pass

    def save(self):
        try:
            with open(CONFIG_PATH, "w") as f:
                json.dump(self.config, f, indent=2)
        except Exception:
            pass

    def _merge(self, loaded):
        for key, value in loaded.items():
            if key in self.config:
                if isinstance(self.config[key], dict) and isinstance(value, dict):
                    self.config[key].update(value)
                else:
                    self.config[key] = value

    def get(self, key, default=None):
        keys = key.split(".")
        val = self.config
        for k in keys:
            if isinstance(val, dict) and k in val:
                val = val[k]
            else:
                return default
        return val

    def set(self, key, value):
        keys = key.split(".")
        val = self.config
        for k in keys[:-1]:
            if k not in val:
                val[k] = {}
            val = val[k]
        val[keys[-1]] = value
        self.save()


config_manager = ConfigManager()