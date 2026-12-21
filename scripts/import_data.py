"""Extract only the three JSON inputs from the competition archive."""

import json
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "data"
root.mkdir(exist_ok=True)
files = {}
with zipfile.ZipFile(sys.argv[1]) as z:
    for name, count in (("restaurants", 120), ("dishes", 3000), ("intents", 40)):
        info = z.getinfo("twiggy_genie_v1/" + name + ".json")
        if info.file_size > 5000000:
            raise ValueError(name)
        raw = z.read(info)
        rows = json.loads(raw)
        if len(rows) != count or len({row["id"] for row in rows}) != count:
            raise ValueError(name)
        files[name] = raw
for name, raw in files.items():
    (root / (name + ".json")).write_bytes(raw)
print("Imported v1 catalog and intents")
