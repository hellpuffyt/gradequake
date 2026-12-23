# How the pictures were made

    python scripts/render_pictures.py /path/to/chrome-headless-shell

The text in a picture is exactly what the command printed; only the colours are added, and
long lines are broken at 72 characters, as a terminal does. math-verify 0.9.0 must be installed.

`finding-light.png` and `finding-dark.png`:

```sh
gradequake run examples/last_number.py:score \
    --contract answer-line --kind integer | head -n 18
```

`math-verify-light.png` and `math-verify-dark.png`:

```sh
gradequake run examples/adapters/math_verify_scorer.py:score \
    --contract sentence --kind fraction --policy markup \
    | sed -n '1,3p;12,20p'
```

`ci-light.png` and `ci-dark.png`:

```sh
gradequake run examples/last_number.py:score \
    --contract answer-line --kind integer \
    --json report.json > report.txt; \
    echo "exit code $?"; tail -n 3 report.txt
```

`social-preview.png`, 1280 x 640, the output below the title:

```sh
gradequake run examples/last_number.py:score \
    --contract answer-line --kind integer | sed -n '12,18p'
```
