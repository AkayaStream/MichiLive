from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
import sys
errors = []
for line in Path(__file__).with_name("requirements-audited.txt").read_text().splitlines():
    if not line.strip(): continue
    name, expected = line.split("==", 1)
    try: actual = version(name)
    except PackageNotFoundError: actual = "missing"
    if actual != expected: errors.append(f"{name}: {actual} != {expected}")
if errors:
    print("\n".join(errors)); sys.exit(1)
print("Audited package versions match.")
