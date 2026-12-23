"""Run the demo and draw its real output: docs/images/demo.svg and, on request, demo.gif.

    python scripts/render_terminal.py [--gif /path/to/chrome-headless-shell]

The picture contains exactly what the command printed. The GIF also needs ffmpeg.
"""

import argparse
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent.parent
IMAGES = ROOT / "docs" / "images"
ARGS = ["run", "examples/last_number.py:score", "--contract", "answer-line", "--kind", "integer"]
WIDTH, LINE, TOP = 980, 20, 34
COLOURS = {"FALSE ACCEPT": "#ff9e8f", "FALSE REJECT": "#f2cc60", "cause": "#8ddb8c"}


def output() -> list[str]:
    result = subprocess.run(
        [sys.executable, "-m", "gradequake", *ARGS],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )  # fmt: skip
    if result.returncode != 1:
        raise SystemExit(f"unexpected exit code {result.returncode}: {result.stderr}")
    return ["$ gradequake " + " ".join(ARGS), *result.stdout.splitlines(), "$ echo $?", "1"]


def svg(lines: list[str], height: int) -> str:
    rows = []
    for number, line in enumerate(lines):
        colour = next((c for word, c in COLOURS.items() if word in line), "#d7dde5")
        y = TOP + number * LINE
        rows.append(
            f'<text x="20" y="{y}" fill="{colour}" xml:space="preserve">{escape(line)}</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" role="img" aria-label="Terminal output of gradequake">'
        f'<rect width="100%" height="100%" rx="8" fill="#161b22"/>'
        '<g font-family="ui-monospace, Menlo, Consolas, monospace" font-size="14">'
        + "\n".join(rows)
        + "</g></svg>\n"
    )


def gif(lines: list[str], height: int, browser: str) -> None:
    """One picture per finding, as if the output scrolled past."""
    stops = [1, *(i for i, line in enumerate(lines) if i > 1 and not line), len(lines)]
    with tempfile.TemporaryDirectory() as folder:
        frames = []
        for number, stop in enumerate(stops):
            page = Path(folder) / f"{number}.svg"
            page.write_text(svg(lines[:stop], height), encoding="utf-8")
            shot = page.with_suffix(".png")
            subprocess.run(
                [browser, f"--screenshot={shot}", f"--window-size={WIDTH},{height}",
                 "--default-background-color=00000000", page.as_uri()],
                check=True, capture_output=True,
            )  # fmt: skip
            seconds = 5 if stop == len(lines) else 1.2
            frames.append(f"file '{shot}'\nduration {seconds}\n")
        listing = Path(folder) / "frames.txt"
        listing.write_text("".join(frames) + f"file '{shot}'\n", encoding="utf-8")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listing,
             "-vf", "split[a][b];[a]palettegen=max_colors=32[p];[b][p]paletteuse",
             "-fps_mode", "vfr", IMAGES / "demo.gif"],
            check=True,
        )  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gif", metavar="BROWSER")
    args = parser.parse_args()
    lines = output()
    height = TOP + len(lines) * LINE
    IMAGES.mkdir(exist_ok=True)
    (IMAGES / "demo.svg").write_text(svg(lines, height), encoding="utf-8")
    if args.gif:
        gif(lines, height, args.gif)


if __name__ == "__main__":
    main()
