# recipes/layers/

These files are the reusable composition units included from image recipes with `from-file:`.

## Shared layers

- `shared/core-base.yml`: cross-distro low-level core baseline shared by every supported image, including PCP live metrics and local history.
- `shared/core.yml`: distro-neutral core tooling shared by every supported image, layered after `shared/core-base.yml` and any distro-family repository setup.
- `features/cockpit.yml`: Cockpit admin surface shared across the matrix.
- `features/ceph.yml`: shared Ceph host prerequisites.
- `features/k3s.yml`: shared k3s runtime capability.
- `shared/flatpak-base.yml`: workstation Flatpak package baseline, user/system remotes, shared managed app set, policy payloads, and session environment import hook.
- `shared/flatpak-cleanup.yml`: system-scope Flatpak maintenance helper used by startup hooks and `current` targets.
- `shared/flatpak-kde.yml` selects the KDE portal backend and managed media apps.
- `shared/flatpak-gnome.yml`: GNOME portal backend configuration and GNOME-specific managed Flatpaks.
- `shared/flatpak-gnome-legacy.yml`: Alma 9 GNOME managed Flatpak app delta for apps provided natively on modern GNOME lanes.
- `shared/flatpak-cosmic.yml`: COSMIC portal backend configuration and COSMIC Flatpak remotes.
- `shared/workstation-common.yml`: DE-agnostic workstation orchestrator.
- `shared/workstation-media.yml`: shared workstation media/VAAPI runtime baseline; distro/vendor-specific diagnostics and backends remain in their distro or driver layers.
- `shared/workstation-modern.yml`: shared workstation delta reused by the Alma 10 and Fedora lanes.
- `shared/workstation-kde.yml` installs the Plasma Wayland session, SDDM and Dolphin.
- `alma9/kde.yml` and `shared/workstation-kde-modern.yml` select the matching compositor, wallet and Konsole packages for Plasma 5 and 6.
- `shared/workstation-gnome.yml`: GNOME workstation layer.
- `shared/workstation-gnome-modern.yml`: shared GNOME app delta reused by the Alma 10 and Fedora lanes.
- `shared/workstation-cosmic.yml`: shared desktop, apps and panel applets for all COSMIC images. Enables the Storage daemon shipped by the current COPR RPMs.
- `shared/nvidia-base.yml`, `shared/nvidia-common.yml`, `shared/nvidia-open-common.yml`, `shared/nvidia-open.yml`, `shared/nvidia-workstation.yml`: shared NVIDIA lane plumbing, including the NVIDIA PCP PMDA on NVIDIA images only.

## Distro-specific layers

- `alma/core.yml`: Alma-family repository and package-manager setup, including EPEL/CRB enablement and subscription-manager cleanup, required before shared core tooling on Alma-derived images.
- `alma9/core.yml`, `alma10/core.yml`, `fedora/core.yml`: distro-specific core drift layered after the shared core baseline and shared core tooling.
- `alma9/workstation.yml`, `alma10/workstation.yml`, `fedora/workstation.yml`: distro workstation drift layered after the shared workstation substrate.
- `alma9/gnome.yml`, `alma10/gnome.yml`: GNOME-only distro drift where the shared GNOME layers are not enough.
- `alma/cosmic.yml`: Enterprise COSMIC COPR setup for Alma 9 and Alma 10. Also installs `gui-scale-applet` and the standalone `openconnect-gui` on Alma. The shared workstation substrate supplies NetworkManager OpenConnect support.
- `fedora/cosmic.yml`: adds the signed [COSMIC extensions COPR](https://copr.fedorainfracloud.org/coprs/ligenix/cosmic-ext/) for `cosmic-ext-*` and `inputplumber`. Fedora packages supply the rest of the COSMIC desktop.
- `fedora/nvidia-open.yml`, `fedora/nvidia-580.yml`: Fedora GPU lanes, including the proprietary R580 akmod-built lane.
- `fedora/nvidia-workstation.yml`: common Fedora NVIDIA workstation extras with explicit R580, x64 open and ARM open package sources. Negativo17 repos are restored only for this transaction and removed afterward.
- `alma9/nvidia-580.yml`: the Alma 9 implementation of the public NVIDIA 580 lane shared by server and workstation images, using Alma/NVIDIA prebuilt module-stream kmods.
- `alma9/nvidia-workstation.yml`: Alma 9 NVIDIA workstation-only media backend additions, kept out of the server lane.

## Feature layers

`features/` holds technology-focused add-ons that belong to active supported images but still deserve an explicit composition boundary.
