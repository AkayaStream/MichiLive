
import json
import random
import threading
import time

import requests
from websocket import WebSocketApp

from integrations.twitch.oauth_manager import TwitchOAuthManager


EVENTSUB_URL = "wss://eventsub.wss.twitch.tv/ws"
SUBSCRIPTION_URL = "https://api.twitch.tv/helix/eventsub/subscriptions"

REDEMPTION_EVENT = (
    "channel.channel_points_custom_reward_redemption.add"
)


class TwitchEventSubClient:
    def __init__(self, client_id=None):
        self.client_id = client_id.strip() if isinstance(client_id, str) else client_id
        self.oauth = TwitchOAuthManager(self.client_id) if self.client_id else None

        self.ws = None
        self.thread = None
        self.watchdog_thread = None

        self.pending_ws = None
        self.pending_thread = None
        self.pending_started = None

        self.session_id = None
        self.connected = False
        self.subscribed = False

        self.stop_event = threading.Event()
        self.lock = threading.RLock()

        self.last_message_time = None
        self.keepalive_timeout = 30
        self.reconnect_attempt = 0

        self.access_token = None
        self.broadcaster_id = None

    def prepare_authentication(self):
        """Vérifie et renouvelle le token si nécessaire."""
        if not self.client_id:
            raise RuntimeError(
                "Client ID Twitch manquant. Configurez un client_id avant de démarrer le client EventSub."
            )
        if self.oauth is None:
            self.oauth = TwitchOAuthManager(self.client_id)

        token = self.oauth.get_valid_access_token()
        identity = self.oauth.validate_token()

        if not identity:
            raise RuntimeError("Token Twitch invalide.")

        if identity.get("client_id") != self.client_id:
            raise RuntimeError("Client ID incorrect.")

        if "channel:read:redemptions" not in identity.get(
            "scopes", []
        ):
            raise RuntimeError(
                "Autorisation channel:read:redemptions manquante."
            )

        with self.lock:
            self.access_token = token
            self.broadcaster_id = identity["user_id"]

        print("[TWITCH] Compte :", identity["login"])
        print("[TWITCH] Authentification validée.")

    def create_subscription(self):
        """Crée un abonnement pour une nouvelle session."""
        with self.lock:
            session_id = self.session_id
            broadcaster_id = self.broadcaster_id
            token = self.access_token

        if not all((session_id, broadcaster_id, token)):
            raise RuntimeError("Session Twitch incomplète.")

        payload = {
            "type": REDEMPTION_EVENT,
            "version": "1",
            "condition": {
                "broadcaster_user_id": broadcaster_id
            },
            "transport": {
                "method": "websocket",
                "session_id": session_id
            }
        }

        headers = {
            "Authorization": f"Bearer {token}",
            "Client-Id": self.client_id,
            "Content-Type": "application/json"
        }

        response = requests.post(
            SUBSCRIPTION_URL,
            headers=headers,
            json=payload,
            timeout=8
        )

        print("[TWITCH] Abonnement HTTP :", response.status_code)

        if response.status_code != 202:
            print("[TWITCH] Abonnement refusé :", response.text)
            return False

        print("[TWITCH] Abonnement EventSub accepté !")
        return True

    def make_websocket(self, url):
        """Construit une connexion WebSocket Twitch."""
        return WebSocketApp(
            url,
            on_open=self.on_open,
            on_message=self.on_message,
            on_error=self.on_error,
            on_close=self.on_close
        )

    def run_websocket(self, ws):
        """Exécute une connexion WebSocket."""
        try:
            ws.run_forever(
                ping_interval=20,
                ping_timeout=10
            )
        except Exception as error:
            if not self.stop_event.is_set():
                print("[TWITCH] Connexion interrompue :", error)

    def on_open(self, ws):
        if not self.stop_event.is_set():
            print("[TWITCH] WebSocket ouvert.")

    def on_message(self, ws, raw_message):
        try:
            data = json.loads(raw_message)
        except (json.JSONDecodeError, TypeError):
            print("[TWITCH] Message JSON invalide.")
            return

        metadata = data.get("metadata", {})
        payload = data.get("payload", {})
        message_type = metadata.get("message_type", "")

        with self.lock:
            is_active = ws is self.ws
            is_pending = ws is self.pending_ws

            if not is_active and not is_pending:
                return

            if is_active:
                self.last_message_time = time.monotonic()

        if message_type == "session_welcome":
            session = payload.get("session", {})
            session_id = session.get("id")

            if not session_id:
                print("[TWITCH] Session sans identifiant.")
                ws.close()
                return

            timeout = int(
                session.get("keepalive_timeout_seconds") or 30
            )

            # CAS 1 : Twitch transfère une session existante.
            if is_pending:
                with self.lock:
                    if ws is not self.pending_ws:
                        return

                    old_ws = self.ws

                    self.ws = ws
                    self.pending_ws = None
                    self.pending_started = None

                    self.session_id = session_id
                    self.keepalive_timeout = timeout
                    self.last_message_time = time.monotonic()
                    self.connected = True

                    # On conserve l'état de l'abonnement.
                    # Twitch transfère les abonnements existants.
                    self.reconnect_attempt = 0

                print("[TWITCH] Nouvelle session reçue !")
                print("[TWITCH] Abonnements transférés.")
                print("[TWITCH] Migration réussie !")

                if old_ws and old_ws is not ws:
                    old_ws.close()

                return

            # CAS 2 : Nouvelle connexion après une coupure.
            with self.lock:
                if ws is not self.ws:
                    return

                self.session_id = session_id
                self.connected = True
                self.subscribed = False
                self.keepalive_timeout = timeout
                self.last_message_time = time.monotonic()

            print("[TWITCH] Session EventSub reçue !")

            try:
                success = self.create_subscription()
            except requests.RequestException as error:
                print("[TWITCH] Erreur abonnement :", error)
                success = False

            if success:
                with self.lock:
                    if ws is self.ws:
                        self.subscribed = True
                        self.reconnect_attempt = 0

                print("[TWITCH] EventSub prêt !")
            else:
                print("[TWITCH] Abonnement non établi.")
                ws.close()

        elif message_type == "session_keepalive":
            if is_active:
                print("[TWITCH] Keepalive reçu.")

        elif message_type == "notification":
            subscription = payload.get("subscription", {})
            event = payload.get("event", {})

            if subscription.get("type") == REDEMPTION_EVENT:
                reward = event.get("reward", {})

                print(
                    "[TWITCH] Récompense reçue :",
                    reward.get("title", "Inconnue")
                )
                print(
                    "[TWITCH] Utilisateur :",
                    event.get("user_name", "Inconnu")
                )

        elif message_type == "session_reconnect":
            if not is_active:
                return

            reconnect_url = payload.get(
                "session", {}
            ).get("reconnect_url")

            if reconnect_url:
                self.start_migration(reconnect_url)
            else:
                print(
                    "[TWITCH] Demande de reconnexion "
                    "sans URL."
                )

        elif message_type == "revocation":
            if is_active:
                with self.lock:
                    self.subscribed = False

            print("[TWITCH] Abonnement révoqué.")

    
    def start_migration(self, reconnect_url):
        """Ouvre la nouvelle session sans fermer l'ancienne."""
        if not reconnect_url.startswith(
            "wss://eventsub.wss.twitch.tv/"
        ):
            print("[TWITCH] URL de reconnexion inattendue.")
            return

        with self.lock:
            if self.stop_event.is_set():
                return

            if self.pending_ws is not None:
                print("[TWITCH] Migration déjà en cours.")
                return

            new_ws = self.make_websocket(reconnect_url)

            self.pending_ws = new_ws
            self.pending_started = time.monotonic()

            worker = threading.Thread(
                target=self.run_websocket,
                args=(new_ws,),
                daemon=True,
                name="MichiLive-EventSub-Migration"
            )

            self.pending_thread = worker

            print("[TWITCH] Reconnexion demandée par Twitch.")
            print("[TWITCH] Ouverture de la nouvelle session...")

            # Démarrer le thread sous le verrou.
            # La boucle principale ne pourra pas appeler join()
            # avant que start() ait été exécuté.
            try:
                worker.start()
            except RuntimeError:
                self.pending_ws = None
                self.pending_thread = None
                self.pending_started = None
                raise

    def on_error(self, ws, error):
        if not self.stop_event.is_set():
            print("[TWITCH] Erreur WebSocket :", error)

    def on_close(self, ws, status_code, message):
        with self.lock:
            if ws is self.pending_ws:
                self.pending_ws = None
                self.pending_started = None

                print("[TWITCH] Migration interrompue.")
                return

            if ws is not self.ws:
                return

            self.connected = False
            self.subscribed = False
            self.session_id = None
            self.last_message_time = None

        print("[TWITCH] Connexion fermée :", status_code)

    def run_connection_loop(self):
        """Supervise les connexions et les migrations."""
        while not self.stop_event.is_set():
            with self.lock:
                self.connected = False
                self.subscribed = False
                self.session_id = None
                self.last_message_time = None

            try:
                self.prepare_authentication()

                current_ws = self.make_websocket(EVENTSUB_URL)

                with self.lock:
                    self.ws = current_ws

                print("[TWITCH] Tentative de connexion...")
                self.run_websocket(current_ws)

                
                # Suivre la session active, même après plusieurs migrations.
                tracked_ws = current_ws

                while not self.stop_event.is_set():
                    with self.lock:
                        active_ws = self.ws
                        active_thread = self.pending_thread

                    if active_ws is tracked_ws:
                        # La session suivie s'est terminée.
                        break

                    if active_ws is None or active_thread is None:
                        break

                    # Une migration a remplacé la session suivie.
                    tracked_ws = active_ws

                    while not self.stop_event.is_set():
                        active_thread.join(timeout=1)

                        with self.lock:
                            latest_ws = self.ws

                        # Une autre migration a eu lieu :
                        # retourner chercher le nouveau thread.
                        if latest_ws is not tracked_ws:
                            break

                        if not active_thread.is_alive():
                            break

                    with self.lock:
                        latest_ws = self.ws

                    if latest_ws is tracked_ws:
                        # Le thread actif s'est terminé :
                        # retour au cycle normal de reconnexion.
                        break


            except Exception as error:
                print("[TWITCH] Gestionnaire :", error)

            finally:
                with self.lock:
                    active_ws = self.ws
                    pending_ws = self.pending_ws

                    self.ws = None
                    self.pending_ws = None
                    self.pending_started = None

                    self.connected = False
                    self.subscribed = False
                    self.session_id = None
                    self.last_message_time = None

                if active_ws:
                    active_ws.close()

                if pending_ws and pending_ws is not active_ws:
                    pending_ws.close()

            if self.stop_event.is_set():
                break

            self.reconnect_attempt += 1

            delay = min(
                2 ** min(self.reconnect_attempt, 5),
                30
            ) + random.uniform(0, 1)

            print(
                f"[TWITCH] Reconnexion dans {delay:.1f} secondes..."
            )

            if self.stop_event.wait(delay):
                break

        print("[TWITCH] Gestionnaire arrêté.")

    def watch_connection(self):
        """Surveille les keepalives et les migrations."""
        while not self.stop_event.wait(2):
            with self.lock:
                connected = self.connected
                last_message = self.last_message_time
                timeout = self.keepalive_timeout

                ws = self.ws
                pending_ws = self.pending_ws
                pending_started = self.pending_started

            # Une migration ne doit pas rester bloquée.
            if pending_ws and pending_started:
                if time.monotonic() - pending_started > 12:
                    print("[TWITCH] Migration trop longue.")

                    pending_ws.close()

                    with self.lock:
                        if self.pending_ws is pending_ws:
                            self.pending_ws = None
                            self.pending_started = None

            if not connected or last_message is None:
                continue

            elapsed = time.monotonic() - last_message

            if elapsed > timeout + 10:
                print("[TWITCH] Timeout EventSub détecté.")

                if ws:
                    ws.close()

    def start(self):
        if self.thread and self.thread.is_alive():
            print("[TWITCH] Client déjà démarré.")
            return

        self.stop_event.clear()
        self.reconnect_attempt = 0

        self.thread = threading.Thread(
            target=self.run_connection_loop,
            daemon=True,
            name="MichiLive-EventSub"
        )

        self.watchdog_thread = threading.Thread(
            target=self.watch_connection,
            daemon=True,
            name="MichiLive-EventSub-Watchdog"
        )

        self.thread.start()
        self.watchdog_thread.start()

    def stop(self):
        self.stop_event.set()

        with self.lock:
            ws = self.ws
            pending_ws = self.pending_ws

        if ws:
            ws.close()

        if pending_ws and pending_ws is not ws:
            pending_ws.close()

        current = threading.current_thread()

        for worker in (
            self.thread,
            self.watchdog_thread,
            self.pending_thread
        ):
            if (
                worker
                and worker.is_alive()
                and worker is not current
            ):
                worker.join(timeout=3)
