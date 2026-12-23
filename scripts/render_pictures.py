"""Run the commands below and draw what they print, as PNG files in docs/images/.

    python scripts/render_pictures.py /path/to/chrome-headless-shell

The text in a picture is exactly what the command printed; only the colours are added, and
long lines are broken at 72 characters, as a terminal does. math-verify 0.9.0 must be installed.
"""

import os
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent.parent
IMAGES = ROOT / "docs" / "images"
COLUMNS = 72
LAST_NUMBER = """gradequake run examples/last_number.py:score \\
    --contract answer-line --kind integer"""
COMMANDS = {
    "finding": f"{LAST_NUMBER} | head -n 18",
    "math-verify": r"""gradequake run examples/adapters/math_verify_scorer.py:score \
    --contract sentence --kind fraction --policy markup \
    | sed -n '1,3p;12,20p'""",
    "ci": rf"""{LAST_NUMBER} \
    --json report.json > report.txt; \
    echo "exit code $?"; tail -n 3 report.txt""",
}
SOCIAL = f"{LAST_NUMBER} | sed -n '12,18p'"
THEMES = {
    "light": {"back": "#f6f8fa", "text": "#1f2328", "bad": "#b42318", "cause": "#116329"},
    "dark": {"back": "#161b22", "text": "#d7dde5", "bad": "#ff9e8f", "cause": "#8ddb8c"},
}


def run(command: str) -> str:
    """The output of a shell command, run where its files do not stay behind."""
    path = f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "examples").symlink_to(ROOT / "examples")
        result = subprocess.run(
            command, shell=True, cwd=folder, env={**os.environ, "PATH": path},
            capture_output=True, text=True, check=True,
        )  # fmt: skip
    if not result.stdout.strip():
        raise SystemExit(f"no output from: {command}\n{result.stderr}")
    return result.stdout.rstrip("\n")


def rows(text: str, theme: dict[str, str]) -> list[str]:
    """One HTML line for each line on the screen."""
    lines = []
    for line in text.split("\n"):
        bad = "FALSE ACCEPT" in line or "FALSE REJECT" in line or line.startswith("exit code")
        colour = theme["bad" if bad else "cause" if line.startswith("   cause") else "text"]
        for start in range(0, max(len(line), 1), COLUMNS):
            part = escape(line[start : start + COLUMNS])
            lines.append(f'<span style="color:{colour}">{part}</span>')
    return lines


def shoot(browser: str, html: str, size: tuple[int, int], scale: int, target: Path) -> None:
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder) / "page.html"
        page.write_text(f'<!doctype html><meta charset="utf-8">{html}', encoding="utf-8")
        subprocess.run(
            [browser, f"--screenshot={target}", f"--window-size={size[0]},{size[1]}",
             f"--force-device-scale-factor={scale}", "--hide-scrollbars", page.as_uri()],
            check=True, capture_output=True,
        )  # fmt: skip


def terminal(lines: list[str], theme: dict[str, str], font: int, padding: int) -> str:
    return (
        f'<pre style="margin:0;padding:{padding}px;background:{theme["back"]};'
        f'color:{theme["text"]};font:{font}px/1.5 ui-monospace,Menlo,Consolas,monospace">'
        + "\n".join(lines)
        + "</pre>"
    )


def main() -> None:
    browser = sys.argv[1]
    IMAGES.mkdir(exist_ok=True)
    notes = ["# How the pictures were made\n", (__doc__ or "").split("\n\n", 1)[1]]
    for name, command in COMMANDS.items():
        text = f"$ {command}\n{run(command)}"
        for mode, theme in THEMES.items():
            lines = rows(text, theme)
            html = f'<body style="margin:0;background:{theme["back"]}">' + terminal(
                lines, theme, 20, 24
            )
            size = (COLUMNS * 12 + 60, len(lines) * 30 + 48)
            shoot(browser, html, size, 2, IMAGES / f"{name}-{mode}.png")
        notes.append(f"`{name}-light.png` and `{name}-dark.png`:\n\n```sh\n{command}\n```\n")
    dark = THEMES["dark"]
    html = (
        f'<body style="margin:0;background:{dark["back"]};color:{dark["text"]};'
        'font-family:system-ui,sans-serif"><div style="padding:56px 64px 28px">'
        '<div style="font-size:76px;font-weight:700">gradequake</div>'
        '<div style="font-size:32px;margin-top:8px">Finds where the code that marks an LLM answer '
        "right or wrong is itself wrong</div></div>"
        '<div style="margin:0 64px;border:1px solid #3d444d;border-radius:10px;overflow:hidden">'
        + terminal(rows(run(SOCIAL), dark), dark, 25, 24)
        + "</div>"
    )
    shoot(browser, html, (1280, 640), 1, IMAGES / "social-preview.png")
    notes.append(
        f"`social-preview.png`, 1280 x 640, the output below the title:\n\n```sh\n{SOCIAL}\n```\n"
    )
    (IMAGES / "README.md").write_text("\n".join(notes), encoding="utf-8")


if __name__ == "__main__":
    main()
