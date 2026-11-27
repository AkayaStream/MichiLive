"""Local configuration and bounded admission for Twitch event reactions."""
import json
import os
import re
import time
from collections import OrderedDict, deque

VARIABLES = {'follow': ('user',), 'sub': ('user', 'tier'),
             'resub': ('user', 'tier', 'months'), 'bits': ('user', 'bits'),
             'gift_sub': ('user', 'tier', 'count')}
TOKEN = re.compile(r'\{([a-zA-Z_][a-zA-Z_0-9]*)\}')

class EventReactions:
    def __init__(self, path, log):
        self.path = path
        self.log = log
        self.seen = OrderedDict()
        self.sent = deque()
        self.rules = self.normalize({})
        try:
            self.rules = self.normalize(json.loads(path.read_text(encoding='utf-8')))
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            log('WARNING', 'Event reactions', str(exc))

    @staticmethod
    def normalize(data):
        data = data if isinstance(data, dict) else {}
        result = {}
        for kind, variables in VARIABLES.items():
            rule = data.get(kind, {})
            rule = rule if isinstance(rule, dict) else {}
            message = rule.get('message', '')
            message = message if isinstance(message, str) else ''
            result[kind] = {'enabled': rule.get('enabled') is True, 'message': message}
        return result

    def save(self, data):
        rules = self.normalize(data)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(rules, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(temp, self.path)
        self.rules = rules

    def handle(self, event, connected, enqueue):
        kind = event.get('type')
        rule = self.rules.get(kind, {})
        if not rule.get('enabled'):
            return False
        event_id = event.get('event_id')
        if event_id:
            if event_id in self.seen:
                return False
            self.seen[event_id] = None
            if len(self.seen) > 2048:
                self.seen.popitem(last=False)
        if not connected:
            self.log('WARNING', 'Event reactions', 'Bot disconnected; reaction skipped.')
            return False
        values = {key: event.get(key) for key in VARIABLES[kind]}
        values['user'] = event.get('user') or 'Anonyme'
        if event.get('is_anonymous'):
            values['user'] = 'Anonyme'
        template = rule['message']
        tokens = TOKEN.findall(template)
        if any(key not in values or values[key] is None for key in tokens):
            self.log('WARNING', 'Event reactions', f'{kind}: invalid or missing variable.')
            return False
        message = TOKEN.sub(lambda m: str(values[m.group(1)]), template).strip()
        if not message or len(message.encode('utf-8')) > 500:
            self.log('WARNING', 'Event reactions', f'{kind}: invalid message length.')
            return False
        now = time.monotonic()
        while self.sent and now - self.sent[0] >= 30:
            self.sent.popleft()
        if len(self.sent) >= 5:
            self.log('WARNING', 'Event reactions', f'{kind}: rate limit; reaction skipped.')
            return False
        if not enqueue('event:' + kind, message):
            self.log('WARNING', 'Event reactions', f'{kind}: queue unavailable.')
            return False
        self.sent.append(now)
        self.log('INFO', 'Event reactions', f'{kind}: reaction queued.')
        return True
