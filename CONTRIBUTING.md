# Contributing

Try a small change in an isolated checkout. Good first contributions include a tested non-interactive profile recipe, an accessibility fix or a platform test.

1. Reproduce the problem with fictional names and a temporary project.
2. Write down the operating system, Python and CLI versions, expected outcome and observed result.
3. Add a focused regression test. Run `python -m unittest -v`.
4. For a dashboard change, check 320 px and desktop widths with a keyboard. For a launcher change, verify that Preview starts nothing and that failures can be retried independently.
5. Review the diff for personal paths, account names, provider output, tokens, databases and machine identifiers. Submit a small pull request describing what you verified.

Profile recipes should explain what the executable can access, how to restrict it and how to tell that it finished. Do not submit a real profile or private transcript. Keep examples independent of paid services.
