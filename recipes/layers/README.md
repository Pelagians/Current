# Recipe layers

Paths here are relative to `recipes/layers/`. Each image selects a platform
core and a role. Keep shared package sequences in these layers. Keep exceptions
visible in the [image recipe](../README.md) when their position varies by image.

## Where to edit

| Change | Layer |
| --- | --- |
| Base packages, OS identity, runtime files and CLI | [shared/core-base.yml](shared/core-base.yml) |
| k3s, PCP and Tailscale | [shared/services.yml](shared/services.yml) |
| System groups, kernel arguments and masked units | [shared/system-policy.yml](shared/system-policy.yml) |
| EPEL, CRB, Alma package manager and repository setup | [alma/core.yml](alma/core.yml) |
| Operator tools, Distrobox links, Cockpit and Ceph module configuration | [shared/core.yml](shared/core.yml) |
| Server-only Ceph and LVM packages | [shared/server.yml](shared/server.yml) |
| x86_64 ROCm packages, before NVIDIA | [fedora/core.yml](fedora/core.yml), [alma10/core.yml](alma10/core.yml) |
| Shared Flatpak packages, maintenance, remotes and managed apps | [shared/flatpak-base.yml](shared/flatpak-base.yml) |
| Workstation hardware, media, diagnostics, graphical login and user tools | [shared/workstation-common.yml](shared/workstation-common.yml) |
| Workstation additions for Alma 10 and Fedora | [shared/workstation-modern.yml](shared/workstation-modern.yml) |
| Desktop packages, portal, managed apps and login checks | [GNOME](shared/workstation-gnome.yml), [COSMIC](shared/workstation-cosmic.yml), [KDE](shared/workstation-kde.yml) |
| NVIDIA toolkit, metrics and kernel arguments | [shared/nvidia-base.yml](shared/nvidia-base.yml) |
| Open driver helper used by both distro families | [shared/nvidia-open-common.yml](shared/nvidia-open-common.yml) |

## Platform differences

- [Alma 9](alma9/), [Alma 10](alma10/) and [Fedora](fedora/) each have a
  `core.yml` and a `workstation.yml`. These include the shared layers first
  and finish with platform packages. [Alma](alma/) holds changes for both Alma releases.
- [Desktop differences](../../docs/maintainers/workstation-layering.md) include
  Plasma 5 and 6 packages, GNOME apps on Alma 9 and distro-specific COSMIC sources.
- [CPU differences](../../docs/maintainers/arm-image-lanes.md) include the
  ARM prerequisites and x86_64 ROCm transactions. Preserve their order relative
  to the packages that consume them and to driver setup.
- [NVIDIA layers](../../docs/maintainers/runtime-contracts.md#nvidia-contract)
  separate the driver from workstation display extras. Alma and Fedora select
  different package sources.

When moving a module, keep its position and transaction boundaries intact.
Use a section in the owning layer for steps that always run together. Split
out a file when recipes select it independently or share it in different sequences.
