"""Windows global hotkey; no keyboard hook or third-party dependency."""
import sys
import ctypes
from ctypes import wintypes

DEFAULT_HOTKEY = '2:96'
HOTKEY_ID = 0x4D43
WM_HOTKEY = 0x0312


def parse_hotkey(value):
    if value == '':  # Legacy V0.3 placeholder, not a user choice.
        value = DEFAULT_HOTKEY
    try:
        mods, key = map(int, value.split(':'))
        if 1 <= mods <= 15 and (0x30 <= key <= 0x39 or 0x41 <= key <= 0x5A or 0x60 <= key <= 0x87 or key in (0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E)) and key != 0x7B:
            return mods, key
    except (ValueError, AttributeError):
        pass
    return None


def hotkey_text(value):
    pair = parse_hotkey(value)
    if not pair:
        return ''
    mods, key = pair
    names = [name for flag, name in ((2, 'Ctrl'), (4, 'Shift'), (1, 'Alt'), (8, 'Win')) if mods & flag]
    special = {0x20:'Space', 0x21:'Page Up', 0x22:'Page Down', 0x23:'End', 0x24:'Home', 0x25:'Left', 0x26:'Up', 0x27:'Right', 0x28:'Down', 0x2D:'Insert', 0x2E:'Delete', 0x6A:'NumPad *', 0x6B:'NumPad +', 0x6C:'NumPad Separator', 0x6D:'NumPad -', 0x6E:'NumPad .', 0x6F:'NumPad /'}
    name = (f'NumPad {key-0x60}' if 0x60 <= key <= 0x69 else f'F{key-0x6F}' if 0x70 <= key <= 0x87 else special.get(key, chr(key)))
    return ' + '.join(names + [name])


class GlobalHotkey:
    def __init__(self):
        self.hwnd = None
        self.pair = None
        self.user32 = None
        if sys.platform == 'win32':
            self.user32 = ctypes.WinDLL('user32', use_last_error=True)
            self.user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
            self.user32.RegisterHotKey.restype = wintypes.BOOL
            self.user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            self.user32.UnregisterHotKey.restype = wintypes.BOOL

    def clear(self):
        if self.hwnd is not None:
            self.user32.UnregisterHotKey(self.hwnd, HOTKEY_ID)
        self.hwnd = self.pair = None

    def register(self, hwnd, value):
        pair = parse_hotkey(value)
        if self.hwnd == hwnd and self.pair == pair and pair:
            return 'active'
        self.clear()
        if not pair:
            return 'unset'
        if self.user32 is None:
            return 'unsupported'
        if not self.user32.RegisterHotKey(hwnd, HOTKEY_ID, pair[0] | 0x4000, pair[1]):
            return 'conflict'
        self.hwnd, self.pair = hwnd, pair
        return 'active'
