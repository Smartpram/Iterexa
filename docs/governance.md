# Repository Governance and Release Controls

## Required GitHub settings

Configure branch protection for the default branch:

- Require a pull request before merging.
- Require approval from at least one reviewer.
- Require status checks to pass before merging.
- Required checks:
  - `Test (Python 3.11)`
  - `Test (Python 3.12)`
  - `Test (Python 3.13)`
  - `Adversarial policy tests`
  - `Dependency audit`
  - `Docker sandbox integration`
- Require branches to be up to date before merging.
- Do not allow bypass except for explicitly listed repository administrators.
- Restrict tag publication to authorized maintainers.
- Require CD workflow review for release tags.

## Release gate

A release tag is acceptable only when:

1. CI test matrix is green.
2. Adversarial suite is green.
3. Dependency audit is green.
4. Distribution artifacts build successfully.
5. Model provenance is complete for any model run manifest.
6. Audit and patch verification requirements pass.

## External settings limitation

GitHub repository settings are not verifiable from source files alone. These rules must be applied in repository hosting settings and periodically reviewed.
