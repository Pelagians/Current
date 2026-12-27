# Runtime Contracts

These contracts define the owners of shared behavior and the safeguards that changes must preserve. See [image architecture](image-architecture.md) for assembly and manifest details.

## Cross-distro core contract

Each platform's `core.yml` assembles the same baseline in build order.

1. `shared/core-base.yml` installs base packages, Vulkan tools, branding, OS
   metadata, runtime files and the Current command. It includes
   `shared/services.yml` for k3s, PCP and Tailscale, then
   `shared/system-policy.yml` for groups, kernel arguments and masked services.
   k3s server and agent units start disabled. PCP collects local metrics and
   history. Tailscale enrollment remains an administrator choice.
2. Alma images use `alma/core.yml` for EPEL, CRB, subscription-manager cleanup,
   OpenTofu and Helm before the shared package transactions.
3. `shared/core.yml` installs fastfetch, fzf, zstd, GCC, Distrobox and
   podman-compose. It creates Distrobox helper links after installation,
   installs Cockpit and copies the common Ceph module-load settings.
4. The platform finishes its own transactions. For example, Fedora installs
   dnf5-plugins and gets OpenTofu and Helm from its native repositories.

Only servers include `shared/server.yml` for Ceph/RBD kernel modules and LVM
tools. The cluster operator manages storage devices at runtime.

On x86_64, `fedora/core.yml` and `alma10/core.yml` finish with ROCm before
any NVIDIA driver setup. Alma 9 omits ROCm across all its driver variants.

Keep this order on Fedora. In a Fedora 45 x86_64 dependency check, installing
the NVIDIA open stack first selected `ocl-icd`. It conflicts with the
`OpenCL-ICD-Loader` required by `rocm-opencl-devel`, so `--skip-broken` could
silently omit that development package. Resolving ROCm first selected a
loader compatible with both stacks.

## Flatpak contract

`recipes/layers/shared/flatpak-base.yml` is for workstation Flatpak runtime and app governance.

It owns:

- Flatpak and `xdg-desktop-portal` package baseline
- user `flathub` remote for personal installs
- hidden-at-rest admin-managed `org-system` remote, temporarily enumerable for dependency resolution
- shared managed system app set
- Flatpak policy payloads under `files/flatpak/base/`
- graphical session environment import for D-Bus activation and `systemd --user`
- the system maintenance helper from `files/flatpak/cleanup/` used by startup hooks and Justfile targets

Managed system Flatpak transactions require root and use a fixed executable path and root-owned `/run/current-flatpak-maintenance.lock` with `flock`. Sequence: acquire lock, inspect the existing managed remote, enable enumeration and dependency use, run the operation, clean unused refs after a successful update, restore `--no-enumerate --use-for-deps`, release lock. An absent remote is allowed; an existing remote with an unexpected URL, disabled state, or disabled GPG verification is rejected for update/repair/setup. No remote trust keys or URLs are rewritten.

The EXIT trap reports restoration failures without erasing an earlier operation failure. HUP/INT/TERM stop the child before restoring. SIGKILL and power loss cannot be trapped. The next managed operation restores policy; the startup unit also has a locked `ExecStopPost=... ensure` recovery path. Root can still bypass these advisory lifecycle controls.

The BlueBuild v2 `ExecStart` is wrapped as one `setup` transaction, including first-run remote creation. The expected upstream executable is `/usr/libexec/bluebuild/default-flatpaks/system-flatpak-setup`. BlueBuild installs the configured apps. Before releasing the lock, Current verifies the destination apps and [retires previous system defaults](workstation-layering.md#flatpak-layering) by exact app ref. A setup failure, incomplete app list or failed removal leaves the previous list available for retry.

There is no explicit GL/VAAPI extension warmup: Flatpak transaction metadata selects related extensions and hardware-specific branches. Explicit runtime installs auto-pin; historical pins cannot safely be attributed to Current and are left intact. Cleanup only calls `flatpak --system uninstall --unused -y --noninteractive`.

`00-current-flatpak.rules` runs before upstream `org.freedesktop.Flatpak.rules` (which grants some wheel operations silently) and normal distro `50-default.rules`. Current's `25-gnome.rules` does not handle Flatpak. The Flatpak rule permits only `appstream-update` and `metadata-update` without authentication for active local sessions. All other Flatpak actions, including unknown future IDs, require wheel membership and `AUTH_ADMIN`, not `AUTH_ADMIN_KEEP`. A scoped admin-identity rule enforces wheel across distro lanes without changing other services. Per-user operations normally do not invoke the system helper/polkit. Sudo/root authorization remains governed by the host sudo policy, including its credential-cache behavior.

Audit sources: [Flatpak policy and helper](https://github.com/flatpak/flatpak/tree/ddcd5c4ebb545a7a1e7225a96bd44256c61ac5cb/system-helper), [Flatpak transaction dependency and pin handling](https://github.com/flatpak/flatpak/blob/ddcd5c4ebb545a7a1e7225a96bd44256c61ac5cb/common/flatpak-transaction.c), [BlueBuild default-flatpaks v2](https://github.com/blue-build/modules/tree/7d51cca7502a41ef4fd05ad75ff9702f2ef8d147/modules/default-flatpaks/v2/post-boot), and [polkit rule ordering](https://polkit.pages.freedesktop.org/polkit/polkit.8.html). The upstream action set includes `update-remote` and both parental-control overrides; `DeployAppstream` is a D-Bus method, not an allowed polkit action ID.

Behavior tests run through `scripts/validate-runtime-artifacts.sh` using Python 3, Bash, flock, and Node.js. They model runtime branch migration and pin/dependency retention, exercise signal restoration and lock contention, and execute rule decisions and the installed command helpers. These are deterministic mocks, not proof of real Flatpak dependency resolution or a running polkit daemon. Image smoke tests must check the installed Flatpak version/action policy, complete distro/local rule ordering, authentication prompts, BlueBuild/systemd stop behavior, GNOME/KDE branch transitions, and actual graphics extensions. Administrators can override image policy with earlier local rules; inspect both `/etc/polkit-1/rules.d` and `/usr/share/polkit-1/rules.d` in basename order.

## Workstation contract

Each platform's `workstation.yml` starts with `shared/flatpak-base.yml` and
`shared/workstation-common.yml`. The latter owns shared hardware support,
media packages, diagnostics, graphical login, suspend, Homebrew and Brave
Origin. Alma 10 and Fedora then add `shared/workstation-modern.yml` before
their platform packages.

The [desktop layers](workstation-layering.md) select the session, portal
backend and managed Flatpaks together. Each ships a marker from
`files/<desktop>/shared/usr/share/current/workstation/desktop.env` and runs
the display manager check for that desktop. Servers omit these layers and
the workstation Flatpak setup.

## NVIDIA contract

- `shared/nvidia-base.yml` owns the common NVIDIA repo bootstrap, NVIDIA container toolkit setup, NVIDIA PCP PMDA package, copied NVIDIA support payloads, and kernel args.
- `shared/nvidia-open-common.yml` owns the open-driver helper shim.
- `alma/nvidia-common.yml` sets up the CUDA repository and Alma NVIDIA release package.
  `alma/nvidia-open.yml` installs the open driver. Alma 9 also verifies the open
  kernel module in `alma9/nvidia-open.yml` and uses `alma9/nvidia-580.yml` for
  the proprietary variant.
- `alma/nvidia-workstation.yml` adds display tools and kernel arguments.
  `alma9/nvidia-workstation.yml` includes these before the VAAPI backend.
- `fedora/nvidia-open.yml` owns the architecture-specific Fedora open-driver dispatcher on top of the shared NVIDIA layers.
- `fedora/nvidia-580.yml` selects the proprietary R580 contract; `fedora/nvidia-open.yml` selects NVIDIA CUDA packages on x64 and native Negativo17 open modules on ARM. R580 on both CPUs and ARM open use `fedora/nvidia-akmod.yml` for the exact signed header pair, kernel-preserving transactions, image-time module build, flavour/vermagic verification and cleanup. x64 open skips that akmod transaction. ARM open CUDA uses Negativo17's `cuda`/`cuda-devel` packages explicitly.
- `fedora/nvidia-workstation.yml` installs the common workstation userspace extras, selecting the R580, x64 open or ARM open repository from the existing variant and native architecture. Temporary Negativo17 repository files are removed after the transaction.

## Current namespace

`current` is the only project command wrapper. Justfile command payloads live under `/usr/share/current/just`. Runtime data payloads live under `/usr/share/current`. New scripts and workflows use `CURRENT_*` environment variables.

## Command implementation

`files/justfiles/usr/local/bin/current` preserves the public Just command surface.
The larger update/rebase recipes delegate to ordinary executable helpers under
`files/justfiles/usr/libexec/`. Build-only download and NVIDIA transactions live
under `files/scripts/` and are mounted into the build, not installed as runtime
commands. Tests execute those scripts or named Bash functions with isolated
paths and command stubs.

System updates attempt managed Flatpak maintenance when the immutable workstation
marker or the helper is present. A server without either skips that stage; bootc
still runs independently, and any attempted stage failure remains in the final
status. Workstations with a missing helper fail visibly. User updates require
Flatpak on workstations and also update it on servers where it is available.
The immutable workstation marker controls Homebrew eligibility.

The explicit Podman credential-file fallback and rootless Distrobox mount repair
remain until cross-lane and retained-container tests qualify their removal.
Image-time Distrobox helper links are created and checked after installation;
existing executable compatibility helpers are preserved.
