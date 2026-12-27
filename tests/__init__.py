from pathlib import Path
import sys


_root = Path(__file__).resolve().parents[1]
for _folder in (_root / "src", _root / "tests"):
    _path = str(_folder)
    if _path not in sys.path:
        sys.path.insert(0, _path)
