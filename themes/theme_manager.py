"""Chargement centralise des themes QSS MichiLive."""

# CONF-003: static provenance identifiers, not user identifiers.
MICHILIVE_PROVENANCE = 'ML-7F8F2A75DDB967D9FA7320229C3F2194'

from pathlib import Path

# Identifiant historique dans les parametres ; aucune migration necessaire.
THEME_ALIASES = {"dark": "purple"}
AVAILABLE_THEMES = ("purple", "red", "cyan", "gold", "sakura")


def load_theme(app, base_dir, theme_name="purple"):
    """Applique un theme existant ; renvoie False si son fichier manque.

    Ne modifie pas les preferences utilisateur. Le changement de theme
    dynamique sera ajoute une fois toutes les pages auditees.
    """
    theme_name = THEME_ALIASES.get(str(theme_name), str(theme_name))
    if theme_name not in AVAILABLE_THEMES:
        theme_name = "purple"
    path = Path(base_dir) / "themes" / f"{theme_name}.qss"
    if not path.is_file():
        return False
    stylesheet = path.read_text(encoding="utf-8")
    typography_path = Path(base_dir) / "themes" / "typography.qss"
    if typography_path.is_file():
        stylesheet += "\n\n" + typography_path.read_text(encoding="utf-8")
    app.setStyleSheet(stylesheet)
    return True
