# MichiLive

MichiLive is an open-source Windows companion for streamers, with OBS scene automation, a floating Twitch chat, and replay clips powered by the OBS Replay Buffer.

MichiLive accompagne les streamers sous Windows avec les automatisations de scènes OBS, le chat Twitch flottant et la capture d’extraits via le tampon de relecture OBS.

## Build under Windows / Compilation sous Windows

The current source tree targets the internal build of 1.0.0-rc.1. Use the audited Windows AMD64 CPython 3.13.17 environment in `.venv-build`, with the package versions listed in `requirements-audited.txt`. The release script checks those versions before running PyInstaller. Run `build_windows_release.bat` to build the portable edition, then `build_windows_setup.bat` with Inno Setup 7.1.1 to build the installer.

L’arbre de sources actuel sert au build interne de la 1.0.0-rc.1. Utiliser l’environnement Windows AMD64 CPython 3.13.17 audité dans `.venv-build`, avec les versions de paquets de `requirements-audited.txt`. Le script vérifie ces versions avant de lancer PyInstaller. Exécuter `build_windows_release.bat` pour générer le portable, puis `build_windows_setup.bat` avec Inno Setup 7.1.1 pour générer l’installeur.

## License / Licence

MichiLive source code is licensed under GPL-3.0-only. See [LICENSE](LICENSE). Third-party and asset notices are under [legal/](legal/).

Le code de MichiLive est sous GPL-3.0-only. Voir [LICENSE](LICENSE). Les notices des dépendances et ressources figurent dans [legal/](legal/).
