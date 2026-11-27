

# CONF-003: static provenance identifiers, not user identifiers.
MICHILIVE_PROVENANCE = 'ML-C3E88B18A6209E3C87C398B5BB5FFFE9'

import sys
from pathlib import Path

from themes.theme_manager import load_theme
from i18n import set_language

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon

from ui.main_window import MainWindow
from ui.splash_screen import create_splash
from core.config_manager import ConfigManager
from core.diagnostic_manager import (
    setup_diagnostics,
    get_logger,
    shutdown_diagnostics,
)


BASE_DIR = Path(__file__).resolve().parent
from version import APP_VERSION


def main():
    # Initialiser les diagnostics avant Qt et les services Twitch.
    session_id, log_path = setup_diagnostics(
        app_version=APP_VERSION
    )

    logger = get_logger("startup")

    try:
        logger.info("Initialisation de QApplication")

        app = QApplication(sys.argv)
        app.setApplicationName("MichiLive")
        app.setApplicationVersion(APP_VERSION)

        # Icône officielle Windows (indépendante du thème et du splash screen).
        icon_path = BASE_DIR / "assets" / "michilive_app.ico"
        if icon_path.is_file():
            app.setWindowIcon(QIcon(str(icon_path)))
        else:
            logger.warning("Icone de l'application introuvable : %s", icon_path)

        logger.info("Chargement de la configuration")
        config = ConfigManager()
        set_language(config.get("general", "language", "fr"))

        saved_theme = config.get("general", "theme") or "purple"
        logger.info(
            "Configuration chargee - langue=%s theme=%s",
            config.get("general", "language"),
            saved_theme,
        )

        # Appliquer le theme sauvegarde AVANT la creation des widgets.
        # load_theme gere aussi l'ancien identifiant "dark".
        if load_theme(app, BASE_DIR, saved_theme):
            logger.info("Theme %s charge", saved_theme)
        else:
            logger.warning("Theme %s introuvable, tentative de repli sur purple", saved_theme)
            load_theme(app, BASE_DIR, "purple")

        # Afficher la bannière pendant la création de la fenêtre, sans attente artificielle.
        splash = create_splash(BASE_DIR, APP_VERSION)
        splash.show()
        app.processEvents()

        logger.info("Creation de la fenetre principale")
        window = MainWindow(config)
        if icon_path.is_file():
            window.setWindowIcon(QIcon(str(icon_path)))
        window.show()
        splash.finish(window)
        if bool(config.get("general", "start_minimized")):
            # Après le splash : réduction normale ou vers la zone de notification.
            QTimer.singleShot(0, window.showMinimized)

        logger.info("Interface MichiLive affichee")

        return app.exec()

    except Exception:
        logger.error(
            "Erreur non geree pendant le demarrage "
            "ou l'execution de MichiLive"
        )
        raise

    finally:
        shutdown_diagnostics()


if __name__ == "__main__":
    sys.exit(main())
