"""Print the GitHub Actions matrix for the requested sections ("all" or a comma list)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from segments import ORDER
req = (sys.argv[1] if len(sys.argv) > 1 else "all").strip()
ids = ORDER if req in ("", "all") else [x.strip() for x in req.split(",") if x.strip() in ORDER]
print("matrix=" + json.dumps(ids))
