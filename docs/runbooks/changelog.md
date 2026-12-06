# Updating the changelog

For each user-visible change, add a short entry under **Unreleased** in
[CHANGELOG.md](../../CHANGELOG.md). Describe affected CLI or TUI behavior,
compatibility, or installation from the user's perspective. Include upgrade
steps when users need to act. Keep implementation details and CI output in
the pull request.

The historical version headings were reconstructed from source package
versions in [pyproject.toml](../../pyproject.toml). They can describe versions
built or installed directly from source. A published GitHub release is
recorded separately on the
[GitHub Releases page](https://github.com/gertyhiler/sign-box-tools/releases).

When the owner authorizes a release, follow the
[delivery workflow](../workflows/delivery.md). Review the changes since the
previous published tag, reconcile them with **Unreleased**, and make the
release heading match the package version at the candidate revision. For the
first GitHub release, review the candidate history without a comparison tag.
Link published versions to their actual tags or release pages.
