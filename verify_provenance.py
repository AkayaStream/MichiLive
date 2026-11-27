"""Read compiled code objects without executing MichiLive."""
import marshal, types
from pathlib import Path
from PyInstaller.archive.readers import CArchiveReader
MARKERS = {'version.py': {'MICHILIVE_PROVENANCE': 'ML-3459A0FA2C18F939ACB8942BC0C8D37C', 'MICHILIVE_PRODUCT_ID': 'da6a3ca5-1560-43e9-82b9-b06089e3b1e8'}, 'main.py': {'MICHILIVE_PROVENANCE': 'ML-C3E88B18A6209E3C87C398B5BB5FFFE9'}, 'core/diagnostic_manager.py': {'MICHILIVE_PROVENANCE': 'ML-F9A7F77E49A1A08717D463D509520F4B'}, 'core/clip_manager.py': {'MICHILIVE_PROVENANCE': 'ML-AD4ED22545C9D81F7DFB5A21B955FA68'}, 'core/command_engine.py': {'MICHILIVE_PROVENANCE': 'ML-F896854CE099FBFB3C60A504CF4B4C91'}, 'themes/theme_manager.py': {'MICHILIVE_PROVENANCE': 'ML-7F8F2A75DDB967D9FA7320229C3F2194'}}
root=Path(__file__).resolve().parent
archive=CArchiveReader(str(root/'dist/MichiLive/MichiLive.exe'))
pyz=archive.open_embedded_archive('PYZ.pyz')
failed=[]
for path, values in MARKERS.items():
    module=path[:-3].replace('/','.')
    code=marshal.loads(archive.extract('main')) if module=='main' else pyz.extract(module)
    for key,value in values.items():
        ok=isinstance(code,types.CodeType) and key in code.co_names and value in code.co_consts
        print(('OK' if ok else 'FAIL'),module,key)
        if not ok: failed.append((module,key))
raise SystemExit(1 if failed else 0)
