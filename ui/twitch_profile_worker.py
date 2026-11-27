
import keyring
import requests

from PySide6.QtCore import QThread, Signal

from integrations.twitch.oauth_manager import (
    TwitchOAuthManager,
    SERVICE_NAME,
)


class TwitchProfileWorker(QThread):
    profile_loaded = Signal(dict)
    profile_missing = Signal()
    profile_failed = Signal(str, bool)

    def __init__(self, client_id, account_type="broadcaster"):
        super().__init__()

        self.client_id = client_id
        self.account_type = account_type

    def run(self):
        try:
            oauth = TwitchOAuthManager(
                self.client_id,
                self.account_type,
            )

            # Pas de compte enregistré : aucune requête inutile.
            access = keyring.get_password(
                SERVICE_NAME,
                f"{self.account_type}_access_token",
            )
            refresh = keyring.get_password(
                SERVICE_NAME,
                f"{self.account_type}_refresh_token",
            )

            # Compatibilité avec les anciens tokens diffuseur.
            if self.account_type == "broadcaster":
                access = access or keyring.get_password(
                    SERVICE_NAME, "access_token"
                )
                refresh = refresh or keyring.get_password(
                    SERVICE_NAME, "refresh_token"
                )

            if not access and not refresh:
                self.profile_missing.emit()
                return

            # Validation / renouvellement OAuth.
            identity = oauth.get_identity()

            if self.isInterruptionRequested():
                return

            profile = {
                "id": identity["id"],
                "login": identity["login"],
                "display_name": identity["login"],
                "avatar": None,
            }

            # L'échec du chargement du profil ne doit pas
            # annuler une authentification pourtant valide.
            try:
                token = oauth.get_valid_access_token()

                response = requests.get(
                    "https://api.twitch.tv/helix/users",
                    headers={
                        "Client-ID": self.client_id,
                        "Authorization": f"Bearer {token}",
                    },
                    params={"id": identity["id"]},
                    timeout=10,
                )
                response.raise_for_status()

                users = response.json().get("data", [])

                if users:
                    user = users[0]

                    profile["display_name"] = user.get(
                        "display_name",
                        identity["login"],
                    )

                    image_url = user.get("profile_image_url")

                    if image_url and image_url.startswith(
                        "https://"
                    ):
                        image_response = requests.get(
                            image_url,
                            timeout=10,
                        )
                        image_response.raise_for_status()

                        # Limite raisonnable pour un avatar.
                        if len(image_response.content) <= 2_000_000:
                            profile["avatar"] = (
                                image_response.content
                            )

            except requests.RequestException as error:
                print(
                    f"Profil Twitch partiellement chargé : {error}"
                )

            if not self.isInterruptionRequested():
                self.profile_loaded.emit(profile)

        except Exception as error:
            if not self.isInterruptionRequested():
                self.profile_failed.emit(str(error), isinstance(error, requests.RequestException))
