# Image recipes

Each public image has one buildable BlueBuild recipe. Both CPU architectures
share it where supported. The [image matrix](../files/base/runtime/usr/share/current/image-matrix.tsv)
maps each image and CPU to its recipe.

These commands list Fedora KDE recipes and show the standard image in build order.
Run them from the repository root.

```bash
python3 scripts/render-image-matrix.py recipes --platform fedora --environment kde
bluebuild generate --display-full-recipe recipes/images/workstation/kde/fedora/core.yml
```

## Reading a recipe

Start with `images/server/<platform>/server*.yml` or
`images/workstation/<desktop>/<platform>/core*.yml`. The optional filename
suffix selects a driver. Read the `from-file` entries in order.

[Fedora KDE](images/workstation/kde/fedora/core.yml) selects four layers.

1. [Fedora core](layers/fedora/core.yml) installs the base system, shared tools, Fedora packages and, on x86_64, ROCm.
2. [Fedora workstation](layers/fedora/workstation.yml) adds Flatpak, workstation defaults and Fedora workstation packages.
3. [Plasma 6](layers/shared/workstation-kde-modern.yml) selects the compositor, printer tools, wallet and terminal.
4. [KDE](layers/shared/workstation-kde.yml) installs the desktop, portal and managed apps, then checks the session.

The recipe finishes with initramfs and signing. Server recipes use
[server packages](layers/shared/server.yml) and omit the workstation and desktop layers.

See the [layer map](layers/README.md) for where to make a change,
[image payloads](../files/README.md) for installed files, and
[architecture notes](../docs/maintainers/arm-image-lanes.md) for CPU exceptions.
