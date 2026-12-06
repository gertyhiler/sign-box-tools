# Contributing

Use [GitHub issues](https://github.com/gertyhiler/sign-box-tools/issues) for
ordinary bugs, questions, and proposed changes. Include the expected and observed
behavior, the affected command, the signboxtools and sing-box versions, and the
operating system. Reproduce with synthetic profiles where possible. Follow the
[security policy](SECURITY.md) for suspected vulnerabilities and the
[code of conduct](CODE_OF_CONDUCT.md) in project discussions.

From the source checkout, prepare dependencies and Git hooks and run the suite:

```bash
make setup
make doctor
make verify
```

Keep changes focused and document user-visible behavior. Update the
[Unreleased section](CHANGELOG.md#unreleased) for changes users will notice, and
use [Conventional Commit subjects](docs/CODING_STANDARDS.md#git-conventions).
Use synthetic configuration in examples, logs, and reports.

For runtime or packaging changes, include the applicable
[Linux or WSL verification](docs/runbooks/wsl.md). In a pull request, describe
the change, the exact revision verified, and any checks skipped by the current
environment. See [Testing](docs/TESTING.md) for test scope and
[Delivery](docs/workflows/delivery.md) for preparing a candidate.
