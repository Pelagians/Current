# Contributing

Use the Current CLI, runtime paths and environment variables. Supported migration
interfaces are listed in [the compatibility policy](docs/compatibility.md).
Start with the [maintainer map](docs/maintainers/README.md) to find the owner of a change.

## Start with the image contract

Find the [image recipe](recipes/README.md) and use the
[layer map](recipes/layers/README.md) to locate the owner. Put shared steps in
the platform core or workstation sequence. Keep desktop packages, portals and
managed apps together. Keep version-specific changes under the matching platform.

Before and after a structural change, compare the affected recipes with
`bluebuild generate --display-full-recipe`. Preserve module order and separate
package transactions unless the change explicitly calls for different behavior.

## Keep public and maintainer docs in sync

User-facing docs live under `docs/user/`.
Maintainer and operator docs live under `docs/maintainers/`.
Decision records live under `docs/decisions/`.

If a change alters the supported image matrix, runtime contracts, validation expectations, or public product identity, update the matching docs in the same change.

## Writing guidance

Use Current for public product language.

Use legacy names only when referring to compatibility aliases, migration behavior, old image references, paths, or environment variables that still exist.

Current should sound practical, upstream-respecting, developer-first, and calm. Avoid AI hype, cyberpunk language, electrical-current metaphors, or claims that Current replaces upstream Linux distributions.

## Validation

Run the smallest meaningful set of checks for your change.

Typical local checks:

```bash
git diff --check
bash ./scripts/validate-runtime-artifacts.sh
bash ./scripts/validate-image-matrix.sh
```

If you touch Alma 9 NVIDIA legacy logic and have the tooling available:

```bash
python3 ./scripts/verify_alma9_nvidia_580.py
```

More detail lives in [docs/maintainers/validation.md](docs/maintainers/validation.md).
