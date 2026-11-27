
import requests

from PySide6.QtCore import QThread, Signal

from integrations.twitch.oauth_manager import (
    TwitchOAuthManager,
    VALIDATE_URL,
)


class TwitchAuthWorker(QThread):
    # Code et adresse à afficher dans MichiLive
    authorization_required = Signal(str, str)

    # Identité du compte authentifié
    authenticated = Signal(dict)

    # Erreur pendant l'authentification
    authentication_failed = Signal(str)

    def __init__(
        self,
        client_id,
        account_type="broadcaster",
        forbidden_user_ids=None,
    ):
        super().__init__()

        self.client_id = client_id
        self.account_type = account_type

        # Identifiants Twitch interdits pour ce rôle.
        self.forbidden_user_ids = {
            str(user_id)
            for user_id in (forbidden_user_ids or [])
            if user_id
        }

        self.oauth = TwitchOAuthManager(
            client_id,
            account_type,
        )

    def run(self):
        try:
            # Demander un code d'autorisation à Twitch.
            device_data = self.oauth.request_device_code()

            if self.isInterruptionRequested():
                return

            # Transmettre le code à l'interface.
            self.authorization_required.emit(
                device_data["user_code"],
                device_data["verification_uri"],
            )

            # Attendre l'autorisation Twitch.
            tokens = self.oauth.wait_for_authorization(
                device_data,
                should_cancel=self.isInterruptionRequested,
            )

            if self.isInterruptionRequested():
                return

            # Vérifier le token avant de le sauvegarder.
            access_token = tokens["access_token"]

            response = requests.get(
                VALIDATE_URL,
                headers={
                    "Authorization": f"OAuth {access_token}"
                },
                timeout=15,
            )
            response.raise_for_status()

            identity = response.json()

            # Vérifier l'application Twitch.
            if identity.get("client_id") != self.client_id:
                raise RuntimeError(
                    "Le token appartient à une autre "
                    "application Twitch."
                )

            # Vérifier les autorisations accordées.
            required_scopes = set(self.oauth.scopes)
            granted_scopes = set(
                identity.get("scopes", [])
            )

            if not required_scopes.issubset(
                granted_scopes
            ):
                raise RuntimeError(
                    "Les autorisations Twitch "
                    "sont insuffisantes."
                )

            # Vérifier l'identité du compte.
            user_id = identity.get("user_id")
            login = identity.get("login")

            if not user_id or not login:
                raise RuntimeError(
                    "Identité Twitch incomplète."
                )

            # -----------------------------------------
            # VÉRIFICATION DES COMPTES EN DOUBLE
            # -----------------------------------------

            if str(user_id) in self.forbidden_user_ids:
                if self.account_type == "bot":
                    raise RuntimeError(
                        "Ce compte Twitch est déjà utilisé "
                        "comme compte diffuseur.\n\n"
                        "Pour connecter un bot secondaire, "
                        "autorise un autre compte Twitch."
                    )

                raise RuntimeError(
                    "Ce compte Twitch est déjà utilisé "
                    "pour un autre rôle dans MichiLive."
                )

            # -----------------------------------------
            # SAUVEGARDE
            # -----------------------------------------

            if self.isInterruptionRequested():
                return

            # On sauvegarde uniquement après validation.
            self.oauth.save_tokens(tokens)

            self.authenticated.emit(identity)

        except Exception as error:
            if not self.isInterruptionRequested():
                self.authentication_failed.emit(
                    str(error)
                )
