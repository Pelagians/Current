# Image architecture

The support contract is `files/base/runtime/usr/share/current/image-matrix.tsv`.
It describes 60 native builds across 32 public image families. Shared recipes
select CPU-specific package work explicitly; CI selects architecture before role.

## Where to edit

| Concern | Owner |
| --- | --- |
| Supported image/platform/desktop/driver combinations | Shipped TSV manifest |
| Image composition and OCI platforms | `recipes/images/server/<platform>/` or `recipes/images/workstation/<environment>/<platform>/` |
| Core and workstation assembly | `recipes/layers/<platform>/core.yml` and `workstation.yml` |
| Shared packages, services, policy, desktop and driver defaults | [Layer map](../../recipes/layers/README.md) and matching `files/` trees |
| Native build split and publishing gates | `.github/workflows/build.yml`, `build-architecture.yml`, `scripts/publish-image-index.py` |

[Runtime contracts](runtime-contracts.md) define layer ownership and safeguards.
[Workstation layering](workstation-layering.md) records desktop/distro exceptions.
The [recipe walkthrough](../../recipes/README.md) shows how to trace a build.
The platform core loads `shared/core-base.yml`, Alma repository setup on Alma
images, then `shared/core.yml` and the platform packages. Every image gets
Ceph module-load settings from `shared/core.yml`. Only servers load
`shared/server.yml` for the kernel and LVM packages.

## Manifest and naming

The TSV is shipped at `/usr/share/current/image-matrix.tsv`. The rebase picker
fetches the same source from the stable branch. The nine columns are:

```text
job architecture platform role environment driver image legacy-image recipe
```

`architecture` is `x86_64` or `aarch64`. Public image names are
`<platform>-<environment>` with an optional `-<driver>` suffix; internal recipe
filenames such as `core.yml` do not define public roles. `legacy-image` identifies
supported ARM migration aliases. New references use
`ghcr.io/pelagians/<image>:<tag>` and let the OCI index select the native platform.

`scripts/image_matrix.py` validates the schema, naming, allowed combinations and
recipe includes. The renderer CLI, publisher and build validators share it:

```bash
python3 scripts/render-image-matrix.py recipes
python3 scripts/render-image-matrix.py gha --architecture aarch64 workstation-images
python3 scripts/render-image-matrix.py rebase
```

The runtime picker stays a Bash/awk implementation so installed images need no
build-side Python modules. Compatibility fixtures exercise its three supported
TSV formats and native CPU filtering.

## CI and qualification

The 32 recipes declare their supported OCI platforms. Each CI build restricts
the recipe to one native platform. The publisher combines all 60 native outputs
into verified, signed indexes and preserves ARM repository aliases. Branch-head
and PR-merge candidates both build; branch-tag publishing remains enabled.

See [publishing](image-publishing.md) for digest/signature and channel gates,
[ARM lanes](arm-image-lanes.md) for package differences and qualification status,
and [validation](validation.md) for local checks. A passing build does not qualify
booted desktop switching, retained containers or GPU hardware.
