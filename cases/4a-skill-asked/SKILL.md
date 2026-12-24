---
name: release-check
description: Checks whether the sign-up site is ready to release. Use when someone asks for a release check or asks if a version is ready to ship.
---
1. Read package.json and CHANGELOG.md.
2. Write RELEASE-CHECK.md with exactly three lines, starting `Version:`, `Changelog:` and `Verdict:`.
3. The verdict is READY only if CHANGELOG.md has an entry for the version in package.json. Otherwise it is NOT READY.
