"""Catalogue de dépannage MichiLive V0.3.

Les codes sont des identifiants proposés pour la documentation ; ils ne sont pas
encore raccordés aux signaux des services. Ce module ne réalise aucune E/S.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ErrorEntry:
    code: str
    title: str
    description: str
    possible_causes: tuple[str, ...]
    user_steps: tuple[str, ...]
    category: str
    severity: str = "warning"
    automatic_recovery: bool = False


_ENTRIES = (
    ErrorEntry("OBS-001", "Connexion OBS indisponible", "MichiLive ne parvient pas à joindre OBS Studio ou la connexion a été interrompue.", ("OBS Studio est fermé.", "Le serveur WebSocket n'est pas activé.", "L'adresse, le port ou le mot de passe ne correspond pas."), ("Démarrer OBS Studio.", "Vérifier le serveur WebSocket dans les paramètres OBS.", "Comparer l'adresse, le port et le mot de passe avec ceux de MichiLive.", "Attendre la tentative de reconnexion automatique."), "obs", automatic_recovery=True),
    ErrorEntry("OBS-002", "Module OBS indisponible", "La bibliothèque Python nécessaire à la connexion OBS est absente.", ("Installation incomplète ou dépendance non incluse.",), ("Réinstaller ou réparer MichiLive depuis une distribution officielle.", "En environnement de développement, vérifier la présence de obsws-python."), "obs", severity="error"),
    ErrorEntry("OBS-003", "Scène OBS introuvable", "La scène demandée n'existe pas sous ce nom dans OBS Studio.", ("La scène a été renommée ou supprimée.", "Le nom enregistré dans MichiLive est différent."), ("Vérifier le nom exact de la scène dans OBS.", "Mettre à jour le nom configuré dans MichiLive."), "obs"),
    ErrorEntry("OBS-004", "Action OBS impossible", "Une action envoyée à OBS Studio a échoué.", ("OBS est déconnecté.", "L'action n'est pas disponible dans l'état actuel d'OBS.", "Le paramètre ciblé n'existe plus."), ("Vérifier l'état de connexion OBS.", "Contrôler la scène ou l'action ciblée.", "Consulter les journaux si le problème persiste."), "obs"),
    ErrorEntry("TWI-001", "Chat Twitch déconnecté", "La connexion WebSocket du chat a été interrompue.", ("Connexion Internet instable.", "Interruption temporaire du service Twitch."), ("Vérifier la connexion Internet.", "Attendre la reconnexion automatique (délai progressif de 2 à 30 secondes)."), "twitch", automatic_recovery=True),
    ErrorEntry("TWI-002", "Autorisation de lecture du chat manquante", "Le compte bot ne dispose pas de l'autorisation user:read:chat.", ("Autorisation absente ou modifiée.",), ("Reconnecter le compte bot et accepter les autorisations demandées.",), "twitch"),
    ErrorEntry("TWI-003", "Identité Twitch incomplète", "L'identifiant du compte diffuseur ou du bot est indisponible.", ("Connexion OAuth expirée ou incomplète.",), ("Reconnecter les comptes Twitch concernés.", "Relancer MichiLive si nécessaire."), "twitch"),
    ErrorEntry("TWI-004", "Abonnement EventSub refusé", "Twitch a refusé l'enregistrement d'un abonnement aux événements.", ("Autorisations insuffisantes.", "Réponse d'erreur de l'API Twitch."), ("Vérifier les autorisations du compte concerné.", "Reconnecter le compte concerné.", "Consulter le détail HTTP dans les journaux si le problème persiste."), "twitch"),
    ErrorEntry("TWI-005", "Abonnement EventSub révoqué", "Twitch a révoqué un abonnement aux événements.", ("Autorisations retirées ou abonnement invalidé.",), ("Reconnecter le compte Twitch concerné.", "Vérifier les autorisations accordées."), "twitch"),
    ErrorEntry("TWI-006", "Indicateur Twitch inactif", "Un indicateur (follow, abonnement ou récompense) n'a pas pu être activé.", ("Permission requise absente du compte diffuseur.", "Abonnement à l'événement refusé."), ("Reconnecter le compte diffuseur dans les paramètres Twitch.", "Vérifier les permissions demandées.", "Consulter les journaux pour identifier l'indicateur concerné."), "twitch"),
    ErrorEntry("TWI-007", "Statut du live indisponible", "MichiLive ne peut pas récupérer les informations du direct ou le nombre de viewers.", ("Erreur réseau.", "Erreur d'autorisation ou réponse API Twitch indisponible."), ("Vérifier Internet et la connexion du compte diffuseur.", "Attendre la prochaine vérification (environ 60 secondes)."), "twitch", automatic_recovery=True),
    ErrorEntry("TWI-008", "Module WebSocket manquant", "La bibliothèque websocket-client est absente de l'installation.", ("Installation incomplète ou dépendance non incluse.",), ("Réinstaller ou réparer MichiLive depuis une distribution officielle.", "En environnement de développement : python -m pip install websocket-client."), "twitch", severity="error"),
    ErrorEntry("CMD-001", "Commande impossible à exécuter", "Une commande locale ou une action associée a échoué.", ("Commande invalide ou service requis indisponible.",), ("Vérifier la configuration de la commande.", "Consulter le message d'erreur dans les journaux."), "commands"),
    ErrorEntry("CFG-001", "Réactions aux récompenses illisibles", "Le fichier local des réactions aux récompenses n'a pas pu être lu.", ("Fichier JSON invalide ou erreur d'accès au fichier.",), ("Vérifier les droits d'accès au dossier de configuration.", "Restaurer une sauvegarde valide si elle existe.", "Reconfigurer les réactions si nécessaire."), "configuration"),
    ErrorEntry('CLP-001', 'Tampon de relecture indisponible', 'La capture nécessite un tampon OBS actif.', ('Tampon désactivé ou arrêté.', 'OBS déconnecté.'), ('Activer le tampon dans OBS.', 'Vérifier la connexion et démarrer le tampon.'), 'clips'),
    ErrorEntry('CLP-002', 'Sauvegarde ou déplacement impossible', 'Le fichier du clip ne peut pas être sauvegardé ou déplacé.', ('Dossier inaccessible.', 'Espace disque insuffisant.', 'Sauvegarde OBS non confirmée.'), ('Vérifier les dossiers et l’espace libre.', 'Chercher le fichier dans le dossier OBS.', 'Consulter les journaux.'), 'clips'),
    ErrorEntry('CLP-003', 'Raccourci global indisponible', 'Windows ne peut pas enregistrer le raccourci.', ('Combinaison réservée ou déjà utilisée.',), ('Choisir une autre combinaison et enregistrer.',), 'clips'),
    ErrorEntry('CLP-004', 'Détection sonore indisponible', 'La surveillance de la source audio ne fonctionne pas.', ('Source absente ou OBS déconnecté.', 'Mode automatique désactivé ou tampon arrêté.'), ('Vérifier OBS et le tampon.', 'Sélectionner une source dans la calibration.', 'Vérifier le mode automatique.'), 'clips'),
)

# Validation des fiches au chargement du catalogue.
for _entry in _ENTRIES:
    for _field_name in ("possible_causes", "user_steps"):
        _items = getattr(_entry, _field_name)
        if not isinstance(_items, tuple) or not all(isinstance(_item, str) for _item in _items):
            raise TypeError(f"{_entry.code}: {_field_name} doit être un tuple de chaînes")



# English text for the help center. Error codes and technical metadata remain stable.
_EN_TEXT = {'OBS-001': ('OBS connection unavailable', 'MichiLive cannot reach OBS Studio or the connection was interrupted.', ('OBS Studio is closed.', 'The WebSocket server is not enabled.', 'The address, port or password does not match.'), ('Start OBS Studio.', 'Check the WebSocket server in OBS settings.', 'Compare the address, port and password with those in MichiLive.', 'Wait for the automatic reconnection attempt.')), 'OBS-002': ('OBS module unavailable', 'The Python library required for the OBS connection is missing.', ('Incomplete installation or missing dependency.',), ('Reinstall or repair MichiLive from an official distribution.', 'In a development environment, check that obsws-python is installed.')), 'OBS-003': ('OBS scene not found', 'The requested scene does not exist under that name in OBS Studio.', ('The scene was renamed or deleted.', 'The name saved in MichiLive is different.'), ('Check the exact scene name in OBS.', 'Update the scene name configured in MichiLive.')), 'OBS-004': ('OBS action failed', 'An action sent to OBS Studio failed.', ('OBS is disconnected.', 'The action is unavailable in the current OBS state.', 'The targeted setting no longer exists.'), ('Check the OBS connection status.', 'Check the target scene or action.', 'Consult the logs if the problem persists.')), 'TWI-001': ('Twitch chat disconnected', 'The chat WebSocket connection was interrupted.', ('Unstable Internet connection.', 'Temporary Twitch service interruption.'), ('Check your Internet connection.', 'Wait for automatic reconnection (progressive delay from 2 to 30 seconds).')), 'TWI-002': ('Missing chat read permission', 'The bot account does not have the user:read:chat permission.', ('Permission missing or changed.',), ('Reconnect the bot account and accept the requested permissions.',)), 'TWI-003': ('Incomplete Twitch identity', 'The broadcaster or bot account ID is unavailable.', ('Expired or incomplete OAuth connection.',), ('Reconnect the affected Twitch accounts.', 'Restart MichiLive if necessary.')), 'TWI-004': ('EventSub subscription rejected', 'Twitch rejected an event subscription request.', ('Insufficient permissions.', 'Error response from the Twitch API.'), ('Check the affected account permissions.', 'Reconnect the affected account.', 'Check the HTTP details in the logs if the problem persists.')), 'TWI-005': ('EventSub subscription revoked', 'Twitch revoked an event subscription.', ('Permissions removed or subscription invalidated.',), ('Reconnect the affected Twitch account.', 'Check the granted permissions.')), 'TWI-006': ('Twitch indicator inactive', 'An indicator (follow, subscription or reward) could not be enabled.', ('Required broadcaster permission is missing.', 'Event subscription rejected.'), ('Reconnect the broadcaster account in Twitch settings.', 'Check the requested permissions.', 'Consult the logs to identify the affected indicator.')), 'TWI-007': ('Live status unavailable', 'MichiLive cannot retrieve live stream information or viewer count.', ('Network error.', 'Authorization error or unavailable Twitch API response.'), ('Check Internet access and the broadcaster account connection.', 'Wait for the next check (about 60 seconds).')), 'TWI-008': ('Missing WebSocket module', 'The websocket-client library is missing from the installation.', ('Incomplete installation or missing dependency.',), ('Reinstall or repair MichiLive from an official distribution.', 'In a development environment: python -m pip install websocket-client.')), 'CMD-001': ('Unable to run command', 'A local command or associated action failed.', ('Invalid command or required service unavailable.',), ('Check the command configuration.', 'Consult the error message in the logs.')), 'CFG-001': ('Unreadable reward reactions', 'The local reward reactions file could not be read.', ('Invalid JSON file or file access error.',), ('Check access permissions for the configuration folder.', 'Restore a valid backup if available.', 'Reconfigure the reactions if necessary.'))}

_EN_TEXT.update({'CLP-001': ('Replay buffer unavailable', 'Capture requires an active OBS buffer.', ('Buffer disabled or stopped.', 'OBS disconnected.'), ('Enable the buffer in OBS.', 'Check the connection and start the buffer.')), 'CLP-002': ('Save or move failed', 'The clip file could not be saved or moved.', ('Folder inaccessible.', 'Insufficient disk space.', 'OBS save not confirmed.'), ('Check folders and free space.', 'Look for the file in the OBS folder.', 'Consult the logs.')), 'CLP-003': ('Global shortcut unavailable', 'Windows cannot register the shortcut.', ('Reserved or already used combination.',), ('Choose another combination and save.',)), 'CLP-004': ('Sound detection unavailable', 'Audio source monitoring is not working.', ('Source missing or OBS disconnected.', 'Automatic mode disabled or buffer stopped.'), ('Check OBS and the buffer.', 'Select a source in calibration.', 'Check automatic mode.'))})

def _localized(entry: ErrorEntry, language: str) -> ErrorEntry:
    if language != "en" or entry.code not in _EN_TEXT:
        return entry
    title, description, causes, steps = _EN_TEXT[entry.code]
    return ErrorEntry(entry.code, title, description, causes, steps,
                      entry.category, entry.severity, entry.automatic_recovery)

ERROR_CATALOG = {entry.code: entry for entry in _ENTRIES}


def get_error(code: str, language: Optional[str] = None) -> Optional[ErrorEntry]:
    """Retourne une fiche par code, ou None si elle n'existe pas."""
    entry = ERROR_CATALOG.get(str(code).strip().upper())
    return _localized(entry, language) if entry is not None else None


def list_errors(category: Optional[str] = None, language: Optional[str] = None) -> tuple[ErrorEntry, ...]:
    """Liste toutes les fiches ou celles d'une catégorie."""
    entries = _ENTRIES if category is None else tuple(entry for entry in _ENTRIES if entry.category == category.lower())
    return tuple(_localized(entry, language) for entry in entries)
