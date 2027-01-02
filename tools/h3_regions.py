"""Writes intel/osint/h3_regions.json: which cells of gpsjam.org lie in which region. Run it again when a region in intel/collect.py or priority_geo.toml changes. Needs `pip install h3`, which the robot itself does not."""
import json
import sys
from pathlib import Path

import h3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from intel.osint.collectors.jamming import coarse  # noqa: E402
from intel.osint.config import PriorityGeo  # noqa: E402

cells = [(coarse(c), *h3.cell_to_latlng(c)) for b in h3.get_res0_cells() for c in h3.cell_to_children(b, 3)]
out = {name: sorted(n for n, la, lo in cells if s <= la <= t and w <= lo <= e) for name, (s, w, t, e) in PriorityGeo().regions.items()}
(ROOT / "intel" / "osint" / "h3_regions.json").write_text(json.dumps({"about": "H3 cells of resolution 3 whose middle lies in each region. Made by tools/h3_regions.py", "regions": out}, separators=(",", ":")) + "\n", "utf8")
print({k: len(v) for k, v in out.items()})
