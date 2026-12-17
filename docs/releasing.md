# Releasing

Versions follow [Semantic Versioning](https://semver.org):

- **patch** (1.0.1): fixes only, no migrations that change data.
- **minor** (1.1.0): new features, backwards-compatible migrations.
- **major** (2.0.0): anything that needs an operator to act on upgrade.

The single source of truth is `__version__` in `septicdue/__init__.py`.
Each CI run adds a build number (the GitHub Actions run number) and the commit,
giving a full version like `1.1.0+57.1a2b3c4` that the app shows in its footer
and at `/version.json`.

## Steps

1. Make sure `main` is green and `CHANGELOG.md` has the changes under
   `## [Unreleased]`.
2. Bump the version and roll the changelog:

   ```bash
   python scripts/bump_version.py minor   # or patch, major, or 1.2.0-rc.1
   ```

3. Commit, tag and push:

   ```bash
   git commit -am "Release v1.1.0"
   git tag -a v1.1.0 -m "v1.1.0"
   git push origin main --follow-tags
   ```

The **Release** workflow then:

1. checks the tag matches `__version__` and that the changelog has a section for it,
2. runs lint and the full test suite on PostgreSQL,
3. builds the wheel and sdist with SHA-256 checksums,
4. publishes `ghcr.io/lobojoel2003/septicdue` for `linux/amd64` and
   `linux/arm64`, tagged `1.1.0`, `1.1`, `1` and `latest`, with an SBOM and
   build provenance,
5. creates the GitHub release from the changelog section and attaches the
   package files, checksums, `docker-compose.yml` and `.env.example`.

A version with a suffix (`1.2.0-rc.1`) becomes a pre-release and does not move
`latest`. To rebuild an existing release, run the workflow manually with the tag.

Between releases, every push to `main` publishes `:edge` and
`:<version>-build.<run>` images for testing.
