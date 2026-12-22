# Contributing

We welcome community pull requests. Start with the behavior you expect, a small example and the limits of your testing. Sign every commit and keep unrelated changes separate. Please use [security guidance](SECURITY.md) for sensitive reports.

Maintainers inspect the full commit history, generated files, dependency changes and workflows as data. We reproduce reports independently in disposable environments without credentials, inherited build caches or networking. We do not run submitted code or installation steps on maintainer computers. If isolation is unavailable, the review pauses. New commits require another review.

A contribution can be accepted after independent validation, verified signatures, required checks and an explicit owner decision. Feedback and revision are the default when a change needs more work. No automatic approval or merge.

## Maintainer workflow

Use a clean checkout with Git, Python 3.12 and Node 22 to reproduce the pull request checks. In a virtual environment run

~~~sh
python3 -m pip install z3-solver==4.13.4.0
bash tools/regressions.sh
~~~

This generates the ignored binary fixtures locally and runs all Python tests under `tests/`, then checks the binaries against `tests/fixtures.sha256`. For intentional code generation changes, review the affected binaries and update their fixture hashes separately. The refresh tool leaves these baselines alone. Name new test modules `test_*.py`. The regression workflow runs with read-only repository permissions and do not run the optional multi-compiler replay.

Stage new source and test files with `git add` so the manifest includes them. Then regenerate the compiler bundle and checksums from the tracked working tree, including unstaged edits. Review the diff before committing.

~~~sh
python3 tools/refresh.py
python3 tools/refresh.py --check
git add docs/compiler.zip SHA256SUMS
~~~

The check builds the bundle in a temporary directory and leaves tracked files untouched. For changes to packaging, the editor or DeFi examples also run

~~~sh
python3 tools/package.py
node --check editor/extension.js
bash defi/features.sh
~~~

Include one positive and one rejecting fixture for new syntax. For optimizer changes supply an unoptimized comparison, invalid inputs, CU measurements and ELF sizes. If executable hashes change, regenerate affected measurements before updating the report. Avoid changes that remove safety checks to improve CU scores. See [security guidance](SECURITY.md) before reporting vulnerabilities. Contributions to the original Rootbit code use the repository MIT license.

## Pull request review

Open draft PRs early for feedback. Before merging, check the following.

1. **Sign every incoming commit.** [Set up commit signing](https://docs.github.com/en/authentication/managing-commit-signature-verification/signing-commits), use `git commit -S` and check that GitHub marks each commit **Verified**. A sign-off with `-s` alone is insufficient. To sign your latest unpublished change, use `git commit --amend --no-edit -S`. Coordinate before rewriting any shared branch.
2. **Run the regression suite and resolve conflicts.** Address maintainer feedback and keep CI green. A passing automated check does not replace technical review.
3. **Treat Greptile as advisory.** Review any findings and respond to relevant issues. You do not need to wait for a review or obtain a 5/5 score. A missing, stale or failed Greptile score alone does not block merging. The [combined check](.github/workflows/greptile.yml) may still appear red. Read its summary and fix any unverified signatures, which remain mandatory.

When Rootbit reaches 50 GitHub stars, maintainers will check eligibility for Greptile for Open Source and verify that reviews work across authors. The milestone does not automatically change merge requirements. Any future change will be documented here before enforcement.
