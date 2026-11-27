"""Traductions MichiLive : dictionnaires JSON UTF-8 et repli sur le français."""
import json
from pathlib import Path

LANG_DIR = Path(__file__).resolve().parent / 'lang'
SUPPORTED_LANGUAGES = ('fr', 'en')
_current_language = 'fr'
_catalogs = {}


def set_language(language):
    """Sélectionne la langue. Retourne la langue effectivement utilisée."""
    global _current_language
    _current_language = language if language in SUPPORTED_LANGUAGES else 'fr'
    return _current_language


def get_language():
    return _current_language


def _catalog(language):
    if language not in _catalogs:
        path = LANG_DIR / f'{language}.json'
        try:
            with path.open(encoding='utf-8') as f:
                data = json.load(f)
            _catalogs[language] = data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            _catalogs[language] = {}
    return _catalogs[language]


def tr(key, **values):
    """Traduit une clé ; repli FR puis clé. Accepte {placeholders}."""
    message = _catalog(_current_language).get(key)
    if message is None:
        message = _catalog('fr').get(key, key)
    if not values:
        return message
    try:
        return message.format(**values)
    except (KeyError, ValueError, IndexError):
        return message
