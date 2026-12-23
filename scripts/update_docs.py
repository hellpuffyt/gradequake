"""Write the transformation table into docs/VERDICTS.md and the example output into README.md."""

import subprocess
import sys
from pathlib import Path

from gradequake.report import catalogue

path = Path(__file__).parent.parent / "docs" / "VERDICTS.md"
head = path.read_text(encoding="utf-8").split("<!-- table -->")[0]
path.write_text(f"{head}<!-- table -->\n\n{catalogue()}\n", encoding="utf-8")

readme = Path(__file__).parent.parent / "README.md"
before, after = readme.read_text(encoding="utf-8").split("<!-- output -->\n```text\n")
command = "run examples/last_number.py:score --contract answer-line --kind integer"
result = subprocess.run(
    [sys.executable, "-m", "gradequake", *command.split()],
    cwd=readme.parent, capture_output=True, text=True, check=False,
)  # fmt: skip
shown = result.stdout.split("\n3. ")[0].rstrip()
rest = after[after.index("```") :]
readme.write_text(f"{before}<!-- output -->\n```text\n{shown}\n{rest}", encoding="utf-8")
