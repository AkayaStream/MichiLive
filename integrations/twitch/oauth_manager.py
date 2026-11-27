"""Twitch OAuth: synchronized per-account refresh, short validation cache and safe diagnostics."""
import threading
import time
import webbrowser

import keyring
import requests

from core.diagnostic_manager import get_logger

DEVICE_URL = "https://id.twitch.tv/oauth2/device"
TOKEN_URL = "https://id.twitch.tv/oauth2/token"
VALIDATE_URL = "https://id.twitch.tv/oauth2/validate"
SERVICE_NAME = "MichiLive-Twitch"
CACHE_SECONDS = 120

SCOPES = {
    "broadcaster": [
        "channel:read:redemptions",
        "user:manage:chat_color",
        "moderator:read:followers",
        "channel:read:subscriptions",
        "bits:read",
        "moderator:manage:shoutouts",
        "channel:manage:polls",
        "channel:manage:broadcast",
    ],
    "bot": [
        "user:read:chat",
        "user:write:chat",
        "user:manage:chat_color",
    ],
}

# Shared by all manager instances in this Python process.
_LOCKS = {name: threading.RLock() for name in SCOPES}
_CACHE = {name: None for name in SCOPES}


class TwitchOAuthManager:
    def __init__(self, client_id, account_type="broadcaster"):
        if account_type not in SCOPES:
            raise ValueError(f"Type de compte Twitch inconnu : {account_type}")
        self.client_id = client_id
        self.account_type = account_type
        self.scopes = SCOPES[account_type]
        self.log = get_logger(f"oauth.{account_type}")
        self._lock = _LOCKS[account_type]
        if account_type == "broadcaster":
            self.migrate_legacy_tokens()

    def _token_key(self, token_type):
        return f"{self.account_type}_{token_type}"

    def _clear_cache(self):
        _CACHE[self.account_type] = None

    def migrate_legacy_tokens(self):
        with self._lock:
            if (keyring.get_password(SERVICE_NAME, self._token_key("access_token"))
                    or keyring.get_password(SERVICE_NAME, self._token_key("refresh_token"))):
                return False
            old_access = keyring.get_password(SERVICE_NAME, "access_token")
            old_refresh = keyring.get_password(SERVICE_NAME, "refresh_token")
            if not old_access or not old_refresh:
                return False
            self.log.info("Verification d'anciens identifiants pour migration")
            try:
                response = requests.get(VALIDATE_URL,
                                        headers={"Authorization": f"OAuth {old_access}"}, timeout=15)
                if response.status_code == 401:
                    self.log.info("Migration ignoree : ancien token invalide")
                    return False
                response.raise_for_status()
                identity = response.json()
                if identity.get("client_id") != self.client_id:
                    self.log.warning("Migration ignoree : application Twitch differente")
                    return False
                self.save_tokens({"access_token": old_access, "refresh_token": old_refresh})
                self.log.info("Migration des identifiants terminee")
                return True
            except requests.RequestException:
                self.log.warning("Migration impossible : erreur reseau ou HTTP")
                raise

    def request_device_code(self):
        self.log.info("Demande de code d'autorisation Twitch")
        try:
            response = requests.post(DEVICE_URL,
                                     data={"client_id": self.client_id,
                                           "scopes": " ".join(self.scopes)}, timeout=15)
            response.raise_for_status()
            self.log.info("Code d'autorisation obtenu")
            return response.json()
        except requests.RequestException as exc:
            self.log.error("Demande de code impossible : %s (HTTP=%s)", type(exc).__name__,
                           getattr(getattr(exc, "response", None), "status_code", "indisponible"))
            raise

    def wait_for_authorization(self, device_data, should_cancel=None):
        device_code = device_data["device_code"]
        interval = max(5, int(device_data.get("interval", 5)))
        deadline = time.monotonic() + int(device_data["expires_in"])
        self.log.info("Attente de validation utilisateur du compte")

        def check_cancelled():
            if should_cancel is not None and should_cancel():
                self.log.info("Autorisation annulee")
                raise InterruptedError("Autorisation Twitch annulée.")

        while time.monotonic() < deadline:
            check_cancelled()
            remaining = min(interval, deadline - time.monotonic())
            while remaining > 0:
                check_cancelled()
                pause = min(0.2, remaining)
                time.sleep(pause)
                remaining = min(remaining - pause, deadline - time.monotonic())
            check_cancelled()
            response = requests.post(TOKEN_URL,
                                     data={"client_id": self.client_id,
                                           "scopes": " ".join(self.scopes),
                                           "device_code": device_code,
                                           "grant_type": "urn:ietf:params:oauth:grant-type:device_code"},
                                     timeout=15)
            check_cancelled()
            result = response.json()
            if response.ok:
                self.log.info("Autorisation utilisateur accordee")
                return result
            error = result.get("message", "")
            if error == "authorization_pending":
                continue
            if error == "slow_down":
                interval += 5
                continue
            self.log.error("Autorisation refusee : HTTP=%s", response.status_code)
            raise RuntimeError(f"Autorisation Twitch échouée : {error}")
        check_cancelled()
        self.log.warning("Autorisation expiree avant validation")
        raise TimeoutError("Le code Twitch a expiré.")

    def save_tokens(self, tokens):
        with self._lock:
            # Write refresh first: if the process exits mid-write, the new refresh
            # credential is less likely to be lost after a successful rotation.
            keyring.set_password(SERVICE_NAME, self._token_key("refresh_token"),
                                 tokens["refresh_token"])
            keyring.set_password(SERVICE_NAME, self._token_key("access_token"),
                                 tokens["access_token"])
            self._clear_cache()
            self.log.info("Identifiants OAuth sauvegardes dans le coffre systeme")

    def has_saved_credentials(self):
        """Local check only; no network or token refresh."""
        with self._lock:
            return bool(keyring.get_password(SERVICE_NAME, self._token_key("access_token"))
                        or keyring.get_password(SERVICE_NAME, self._token_key("refresh_token")))

    def get_access_token(self):
        with self._lock:
            return keyring.get_password(SERVICE_NAME, self._token_key("access_token"))

    def _validate_locked(self, token):
        if not token:
            self.log.info("Aucun access token local")
            return None
        cached = _CACHE[self.account_type]
        if (cached and cached["token"] == token and cached["client_id"] == self.client_id
                and time.monotonic() < cached["until"]):
            return cached["identity"]
        try:
            response = requests.get(VALIDATE_URL,
                                    headers={"Authorization": f"OAuth {token}"}, timeout=15)
            if response.status_code == 401:
                self._clear_cache()
                self.log.info("Access token refuse par Twitch : HTTP=401")
                return None
            response.raise_for_status()
            identity = response.json()
            if identity.get("client_id") != self.client_id:
                self._clear_cache()
                self.log.error("Token rattache a une autre application Twitch")
                raise RuntimeError("Le token appartient à une autre application Twitch.")
            # Do not cache a token close to its Twitch expiration.
            remaining = max(0, int(identity.get("expires_in", 0)))
            ttl = min(CACHE_SECONDS, max(0, remaining - 60))
            if ttl:
                _CACHE[self.account_type] = {
                    "token": token, "client_id": self.client_id,
                    "identity": identity, "until": time.monotonic() + ttl,
                }
            self.log.info("Access token valide : HTTP=%s", response.status_code)
            return identity
        except requests.RequestException as exc:
            self.log.error("Verification du token impossible : %s (HTTP=%s)",
                           type(exc).__name__,
                           getattr(getattr(exc, "response", None), "status_code", "indisponible"))
            raise

    def validate_token(self):
        with self._lock:
            token = keyring.get_password(SERVICE_NAME, self._token_key("access_token"))
            return self._validate_locked(token)

    def _refresh_locked(self):
        refresh_token = keyring.get_password(SERVICE_NAME, self._token_key("refresh_token"))
        if not refresh_token:
            self.log.error("Renouvellement impossible : aucun refresh token local")
            raise RuntimeError("Aucun refresh token enregistré. Une nouvelle connexion Twitch est nécessaire.")
        self.log.info("Debut du renouvellement OAuth")
        try:
            response = requests.post(TOKEN_URL,
                                     data={"client_id": self.client_id,
                                           "grant_type": "refresh_token",
                                           "refresh_token": refresh_token}, timeout=15)
        except requests.RequestException as exc:
            self.log.error("Requete de renouvellement impossible : %s", type(exc).__name__)
            raise
        if response.status_code in (400, 401):
            self.log.error("Renouvellement refuse : HTTP=%s", response.status_code)
            # Avoid propagating untrusted server-provided strings into UI/logs.
            raise RuntimeError(f"Renouvellement Twitch refusé (HTTP {response.status_code}). Reconnecte le compte Twitch.")
        try:
            response.raise_for_status()
        except requests.RequestException as exc:
            self.log.error("Renouvellement en erreur : HTTP=%s type=%s",
                           response.status_code, type(exc).__name__)
            raise
        tokens = response.json()
        if not tokens.get("access_token") or not tokens.get("refresh_token"):
            self.log.error("Reponse de renouvellement incomplete")
            raise RuntimeError("Réponse OAuth incomplète.")
        self.save_tokens(tokens)
        self.log.info("Renouvellement OAuth reussi")
        return tokens["access_token"]

    def refresh_access_token(self, rejected_token=None):
        """Refresh under shared lock; skip if another worker replaced rejected_token."""
        with self._lock:
            current = keyring.get_password(SERVICE_NAME, self._token_key("access_token"))
            if rejected_token is not None and current and current != rejected_token:
                self.log.info("Renouvellement evite : token deja remplace par un autre worker")
                return current
            self._clear_cache()
            return self._refresh_locked()

    def _credentials_locked(self):
        token = keyring.get_password(SERVICE_NAME, self._token_key("access_token"))
        identity = self._validate_locked(token)
        if identity is None:
            token = self._refresh_locked()
            identity = self._validate_locked(token)
            if identity is None:
                raise RuntimeError("Impossible de récupérer l'identité Twitch après renouvellement.")
        return token, identity

    def get_valid_access_token(self):
        with self._lock:
            token, _ = self._credentials_locked()
            return token

    def get_identity(self):
        with self._lock:
            _, identity = self._credentials_locked()
            return {"id": identity.get("user_id"), "login": identity.get("login"),
                    "scopes": identity.get("scopes", [])}

    def disconnect(self):
        with self._lock:
            for token_type in ("access_token", "refresh_token"):
                try:
                    keyring.delete_password(SERVICE_NAME, self._token_key(token_type))
                except keyring.errors.PasswordDeleteError:
                    pass
            self._clear_cache()
            self.log.info("Compte deconnecte : identifiants locaux supprimes")

    def connect(self):
        device_data = self.request_device_code()
        print("\n=== AUTORISATION TWITCH ===")
        print("Compte :", self.account_type)
        print("Code :", device_data["user_code"])
        print("Page :", device_data["verification_uri"])
        webbrowser.open(device_data["verification_uri"])
        print("En attente de l'autorisation...")
        tokens = self.wait_for_authorization(device_data)
        with self._lock:
            self.save_tokens(tokens)
            identity = self._validate_locked(tokens["access_token"])
            if not identity:
                self.log.error("Token recu impossible a valider")
                raise RuntimeError("Le token reçu n'a pas pu être validé.")
            self.log.info("Connexion OAuth terminee")
            return identity
