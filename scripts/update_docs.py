"""Write the transformation table into docs/VERDICTS.md."""

from pathlib import Path

from gradequake.report import catalogue

path = Path(__file__).parent.parent / "docs" / "VERDICTS.md"
head = path.read_text(encoding="utf-8").split("<!-- table -->")[0]
path.write_text(f"{head}<!-- table -->\n\n{catalogue()}\n", encoding="utf-8")
