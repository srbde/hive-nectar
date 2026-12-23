# Security Policy

hive-nectar handles private keys and signs transactions for users, so we take security reports seriously.

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

Use GitHub's private reporting instead: go to the
[Security tab](https://github.com/srbde/hive-nectar/security/advisories/new) and choose
**Report a vulnerability**. This creates a private advisory visible only to the maintainers
and to you.

Please include:

- the affected version(s) and how you installed the package,
- steps to reproduce, or a minimal proof of concept,
- what an attacker could do (for example key disclosure, signing a different transaction
  than the user intended, or code execution from a node response).

Never include real private keys or passphrases in a report. Use dummy keys.

## What to expect

- We aim to acknowledge a report within 3 working days.
- We will keep you updated while we investigate and fix it, and agree a disclosure date with you.
- Fixes are released as a new version with a published security advisory. We credit reporters
  unless you ask us not to.

## Supported versions

Security fixes are made for the latest released version on PyPI. Please upgrade before reporting
an issue against an older release.

## Out of scope

- Vulnerabilities in Hive nodes, Hive-Engine, or other third-party services (report those upstream).
- Problems that need the attacker to already control the user's machine or private keys.
- The well-known public test keys that appear in documentation, examples and tests.
