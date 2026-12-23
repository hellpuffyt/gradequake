"""A scorer as a separate program: one JSON line in, one JSON line out.

gradequake run --exec "python examples/command_scorer.py"
"""

import json
import sys

for line in sys.stdin:
    case = json.loads(line)
    print(json.dumps({"score": case["target"] in case["completion"]}), flush=True)
