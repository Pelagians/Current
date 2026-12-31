# Validation

Use the repo validation scripts as the source of truth for the supported image matrix.

Run from the repository root. Bash and Python 3 run the validators; runtime
fixtures also require Node.js, util-linux (`flock`/`setsid`) and systemd tools.
Tests use temporary roots and mocks, never the host display manager or Flatpak
installation. Negative source assertions fail on matches **and** grep errors.

Primary checks:

- scripts/validate-runtime-artifacts.sh
- scripts/validate-image-matrix.sh

The runtime validator checks shared payloads, image support files, workstation helpers, k3s wiring, Ceph wiring, NVIDIA wiring, and update/rebase commands.

The image-matrix validator checks that recipes, CI, and the shipped matrix describe the same supported image set.

Workstation regression checks run automatically through the runtime validator:

```bash
python3 scripts/tests/test_runtime_workstation_dm.py
```

The reconciliation cases use temporary roots, real offline `systemctl`, and native systemd dependency
verification. They never start/stop the runner's display manager. Workstation
image layers also call the installed helper's `--check gnome|cosmic|kde` mode to
validate native service/config/session and helper/generator/service contracts.
Booted tests remain required by [workstation rebase qualification](workstation-rebase-qualification.md).

The image-matrix validator runs architecture, publication/CPU-transaction and isolated Fedora NVIDIA regressions, plus recipe-graph, download and Distrobox link fixtures. They check the native
rebase picker, legacy matrix compatibility, explicit platforms, and architecture
before role in CI. NVIDIA tests use temporary package and network stubs to check signed header fallback, package identity, signature rejection, matching kernel modules and the host GPU runtime. Native ARM build/boot qualification is tracked in
[ARM candidate status](arm-image-lanes.md). Publication fixtures cover missing,
duplicate and stale native artifacts, source/platform validation, invalid indexes,
signing failures, channel isolation and signing all indexes/aliases before any
public channel advances. They never contact a registry. Real publication must
pass [the gated CI publisher](image-publishing.md).

Flatpak behavior checks are included in the runtime validator and can also run alone:

```bash
python3 scripts/tests/test_runtime_flatpak.py
```

The Flatpak tests require Python 3, Bash, Node.js, and util-linux (`flock`/`setsid`). They use temporary mocks, never host Flatpak installations. Run as an ordinary user to exercise the real root-rejection gate; root containers that cannot change UID report that case as skipped. See the Flatpak section of `runtime-contracts.md` for remaining image integration checks.

## Test entrypoints

All Python regressions are discoverable without a maintained list of filenames:

```bash
python3 -m unittest discover -s scripts/tests -p 'test_*.py' -v
```

The runtime validator runs `test_runtime_*.py`; the matrix validator runs
`test_image_*.py`. The JavaScript policy fixture is called by the Flatpak tests.
Historical decision records and test fixtures are excluded from the active-source
namespace check; active implementation and maintainer/user documentation remain
checked. A historical spelling in a fixture must not make validation pass or fail.

CI builds PR merge candidates automatically. Builds of branches other than
`stable` are manual. See [image publishing](image-publishing.md).

## Build-side contracts

`scripts/image_matrix.py` shares the setup backend's TSV parser and walks
recipe includes with PyYAML. It tracks build stages separately so builder
packages cannot satisfy installed-image checks. The renderer CLI, index
publisher and composition validator share the same inventory.
`validate_image_recipes.py` checks composition. The shell entrypoint also checks
CI wiring and invokes image regression discovery.

Alma 9 R580 builds check the installed prebuilt NVIDIA module and reject DKMS
in `recipes/layers/alma9/nvidia-580.yml`.

Update-helper fixtures cover server/workstation capability handling, independent
stage failures, credential-file precedence, executable wrapper wiring, and
retained Distrobox mount repair with an unchanged backup. These are isolated
fixtures; real retained-container upgrade qualification remains pending.
Build download fixtures execute both CPU paths with real checksum verification
and reject invalid checksums/unknown CPUs before installation.

Unified setup tests are included in runtime discovery; native ISO wrapper tests
are included in matrix discovery. Both use isolated fixtures. See
[unified installer qualification](unified-installer.md#qualification-gates) for
required installed-boot and cross-distribution evidence.
