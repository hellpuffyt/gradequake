# Changelog

This project follows [Semantic Versioning](https://semver.org/).

## 0.1.0 - unreleased

First version.

- Completions with a verdict that follows from their construction: 5 answer kinds, 5 built-in answer
  formats and 44 transformations, with 11 named policies for debatable spellings.
- Search that combines transformations, and shrinking to a minimal cause.
- Scorers as Python callables or as a command that speaks JSON lines.
- Report for the terminal and as JSON, exit codes for CI.
- Benchmark with planted defects and mechanical mutants.
- Adapters for scorers of math-verify, lm-evaluation-harness and inspect-ai.
