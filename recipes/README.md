# recipes/

This tree defines the buildable images and the reusable layers they compose.

## Image tree

```text
recipes/images/
  workstation/
    gnome/
      alma9/
      alma10/
      fedora/
    cosmic/
      alma9/
      alma10/
      fedora/
    kde/
      alma9/
      alma10/
      fedora/
  server/
    alma9/
    alma10/
    fedora/
```

CI runs one matrix per architecture. Both architectures
use the same recipes under `images/server/` and `images/workstation/`, with
explicit platform declarations and architecture-specific package transactions.
See [ARM candidate status](../docs/maintainers/arm-image-lanes.md).

- `workstation` is the flagship desktop role.
- `server` is the headless admin/operator role.
- GNOME, COSMIC and KDE Plasma are workstation environments under the workstation role.

Supported published tags are short and come from the shipped image matrix rather than from the internal filenames.

## How images relate

- Each published destination builds from a distro core that includes `shared/core-base.yml`.
- `bootstrap.yml` builds the [experimental installer payload](../docs/maintainers/unified-installer.md) separately from the published matrix. It shares setup, initramfs and signing with the destinations.
- Workstation recipes build from an explicit distro core plus the shared workstation and environment layers.
- Fedora has both workstation and server recipes.
- The machine-readable support contract lives in `files/base/runtime/usr/share/current/image-matrix.tsv`.
- Retired product lines stay deleted; if the product model changes, update the manifest first and then add recipes intentionally.

## Reading order

1. open the target image under `recipes/images/**`
2. follow each `from-file:` in order
3. use `recipes/layers/README.md` to understand what each layer is allowed to own
4. use `files/README.md` when a `files` module pulls payload trees
