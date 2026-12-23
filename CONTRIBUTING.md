# Contributing

Bug reports, new transformations and results on other scorers are welcome.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer.

```sh
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

gradequake has no runtime dependencies. Please keep it that way.

## Adding a transformation

The bar is the argument for its verdict, not the number of defects it finds.

1. Add it to `src/gradequake/transforms.py`. Fill in `holds` and `fails`: why the verdict is certain,
   and in which task it is not.
2. If a sensible person could want the opposite verdict, give it a policy. When in doubt, it is policy.
3. Teach `benchmarks/reference.py` to read it, without importing gradequake. The tests then check
   every pair with the other transformations.
4. Run `uv run python scripts/update_docs.py` to renew the table in `docs/VERDICTS.md`.

A wrong verdict from gradequake is the most serious kind of bug here. Report it with the target, the
completion and the reason.

## Results on other scorers

Name the version and licence, repeat the result by calling the scorer directly, and describe it
neutrally. Do not copy code from the other project into this repository.

## Pull requests

Keep one topic per pull request and add a line to `CHANGELOG.md`. By contributing you agree that your
work is licensed under the MIT License.
