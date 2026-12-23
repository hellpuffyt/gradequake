# Security

## Reporting

Please report vulnerabilities in private through GitHub: open the **Security** tab of this repository
and choose **Report a vulnerability**. Do not open a public issue. The latest release is supported.

## What to know

- **gradequake runs the scorer you name.** `module:function` and `file.py:function` are imported and
  executed with your permissions, and `--exec` starts a program. There is no sandbox. Do not point it at
  code you do not trust.
- `--exec` splits the command into words and starts it without a shell.
- Problem files are read as JSON and never executed.
- Text from a scorer is stripped of control characters before it is printed. In JSON it is escaped.
- gradequake uses no network and collects nothing.
- A Python callable that never returns blocks the run. Use `--exec`, which has a timeout.
