from pathlib import Path
import sys
root = Path(__file__).resolve().parent / 'dist' / 'MichiLive'
forbidden = {'vcruntime140.dll','vcruntime140_1.dll','msvcp140.dll','msvcp140_1.dll','msvcp140_2.dll','opengl32sw.dll','qt6pdf.dll','qt6virtualkeyboard.dll','vcruntime140.dll','vcruntime140_1.dll','qpdf.dll','qtvirtualkeyboardplugin.dll','msvcp140.dll','vcruntime140.dll','vcruntime140_1.dll'}
required = ['MichiLive.exe', 'python313.dll', 'libssl-3.dll', 'libcrypto-3.dll', 'legal/INTERNAL_ONLY.txt']
missing = [x for x in required if not (root / x).is_file()]
found = [str(x.relative_to(root)) for x in root.rglob('*') if x.is_file() and x.name.lower() in forbidden]
if missing or found:
    print('Missing:', missing, 'Forbidden:', found)
    sys.exit(1)
print('[OK] PATCH08-B distribution checks passed')
