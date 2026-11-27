import copy
import json
import os
import shutil
from pathlib import Path


DEFAULT_CONFIG = {
    "general": {
        "language": "fr",
        "theme": "dark",
        "start_minimized": False,
        "minimize_to_tray": False,
    },
    "twitch": {
        "enabled": False,
        "channel_name": "",
        "bot_account_name": "",
        "use_separate_bot": True,
        "broadcaster_account": "",
        "bot_account": "",
        "default_chat_sender": "bot",
        "auto_connect": False,
        "broadcaster_chat_color": "",
        "bot_chat_color": "",
    },
    "obs": {
        "enabled": False,
        "host": "127.0.0.1",
        "port": 4455,
    },
    "chat": {
        "show_timestamps": True,
        "max_messages": 200,
        "floating_opacity": 100,
        "floating_font_size": 14,
        "floating_topmost": True,
        "floating_indicators": True,
    },
    "applications": {
        "items": [],
    },
    "clips": {
        "enabled": False,
        "auto_start": False,
        "auto_stop": True,
        "post_trigger_delay": 5,
        "show_floating_button": True,
        "show_notifications": True,
        "hotkey": "2:96",
        "hotkey_enabled": True,
        "audio_enabled": False,
        "audio_source": "",
        "audio_threshold": -12,
        "audio_duration": 150,
        "audio_cooldown": 30,
        "use_custom_folder": False,
        "custom_folder": "",
    },
    "local_api": {
        "enabled": False,
        "host": "127.0.0.1",
        "port": 8765,
    },
}


class ConfigManager:
    def __init__(self):
        appdata = os.getenv("APPDATA")
        if appdata:
            self.config_dir = Path(appdata) / "MichiLive"
        else:
            self.config_dir = Path.home() / ".MichiLive"
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config_file = self.config_dir / "config.json"
        self.backup_file = self.config_dir / "config.json.bak"
        self.config = self.load()

    def load(self):
        defaults = copy.deepcopy(DEFAULT_CONFIG)
        if not self.config_file.exists():
            self._write(defaults)
            return defaults
        try:
            with self.config_file.open("r", encoding="utf-8") as file:
                saved = json.load(file)
            if not isinstance(saved, dict):
                raise ValueError("Configuration invalide")
            self._merge(defaults, saved)
            return defaults
        except (OSError, ValueError, TypeError) as error:
            print(f"Erreur de configuration : {error}")
            print("Utilisation des valeurs par défaut. Le fichier original est conservé.")
            if self.backup_file.exists():
                try:
                    with self.backup_file.open("r", encoding="utf-8") as file:
                        backup = json.load(file)
                    if not isinstance(backup, dict):
                        raise ValueError("Sauvegarde invalide")
                    self._merge(defaults, backup)
                    print("Configuration restaurée depuis config.json.bak (en mémoire).")
                except (OSError, ValueError, TypeError) as backup_error:
                    print(f"Sauvegarde de configuration inutilisable : {backup_error}")
            return defaults

    def _merge(self, defaults, saved):
        for key, value in saved.items():
            if key not in defaults:
                continue
            if isinstance(defaults[key], dict):
                if isinstance(value, dict):
                    self._merge(defaults[key], value)
            elif type(value) is type(defaults[key]):
                defaults[key] = value

    def get(self, section, key, default=None):
        return self.config.get(section, {}).get(key, default)

    def set(self, section, key, value):
        if section not in DEFAULT_CONFIG:
            raise KeyError(f"Section inconnue : {section}")
        if key not in DEFAULT_CONFIG[section]:
            raise KeyError(f"Paramètre inconnu : {key}")
        expected_type = type(DEFAULT_CONFIG[section][key])
        if type(value) is not expected_type:
            raise TypeError(
                f"{section}.{key} doit être de type {expected_type.__name__}"
            )
        self.config[section][key] = value

    def save(self):
        # Conserver la dernière configuration valide avant son remplacement.
        # Ne jamais écraser une sauvegarde saine avec un fichier corrompu.
        if self.config_file.exists():
            try:
                with self.config_file.open("r", encoding="utf-8") as file:
                    current = json.load(file)
                if isinstance(current, dict):
                    temporary_backup = self.backup_file.with_suffix(".bak.tmp")
                    shutil.copy2(self.config_file, temporary_backup)
                    temporary_backup.replace(self.backup_file)
            except (OSError, ValueError, TypeError):
                pass
        self._write(self.config)

    def _write(self, data):
        temporary_file = self.config_file.with_suffix(".tmp")
        with temporary_file.open("w", encoding="utf-8") as file:
            json.dump(data, file, indent=4, ensure_ascii=False)
        temporary_file.replace(self.config_file)
