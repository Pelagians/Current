# Workstation Layering

Workstation is the operator desktop and laptop role. GNOME, COSMIC and KDE Plasma are implementations of that role.

## Layer order

Start with the [image recipe](../../recipes/README.md). It selects a platform
core and `<platform>/workstation.yml`, then the desktop and any NVIDIA display
extras. The main NVIDIA driver transaction has its own position in each
image recipe. Fedora R580 workstations build the driver after the desktop.

Each platform's `workstation.yml` includes `shared/flatpak-base.yml` and
`shared/workstation-common.yml` in that order. Alma 10 and Fedora also load
`shared/workstation-modern.yml`. The remaining packages in the platform file
cover distro differences.

## Flatpak layering

`shared/flatpak-base.yml` installs the maintenance helper, Flatpak packages,
policy files and session environment hook. It sets up user `flathub`, the
hidden admin-managed `org-system` remote and the shared apps.

Each desktop's `shared/workstation-<desktop>.yml` installs its portal backend
and adds its managed apps in a `default-flatpaks` module. COSMIC also sets up
the COSMIC remotes. Alma 9's GNOME replacements live in `alma9/gnome.yml`.

The shared Flatpak baseline supplies Déjà Dup for personal backups across
desktop switches. GNOME Disks and COSMIC Storage already restore images to
whole drives. Only KDE adds a USB writer. Plasma includes font management,
so only GNOME and COSMIC select the Fonts RPM.

Server images do not consume these layers and should not receive desktop portal backends or session Flatpak hooks.

The system Flatpak policy is intentionally opinionated. It keeps managed shared apps separate from user-owned `flathub` installs so multi-user machines do not drift into sharing the wrong application state.

The [BlueBuild v2 configurations](https://blue-build.org/reference/modules/default-flatpaks/)
are the source of truth for installs. After BlueBuild succeeds, the existing
`system-flatpak-setup.service` wrapper reads the merged configuration with
BlueBuild's Nushell and verifies the destination apps are present. It removes
only previously managed native-architecture stable apps still from `org-system`
and absent from the destination. It keeps user data and leaves runtime cleanup
to the usual maintenance operation.

The wrapper holds the maintenance lock through reconciliation and atomically
records the managed IDs in `/var/lib/current-flatpak-defaults` after success.
An unsuccessful removal keeps the previous list for a retry. Images predating
that file use `/usr/share/current/workstation/legacy-desktop-flatpaks` for
their first comparison. This migration list covers desktop-specific defaults,
including the three Alma 9 GNOME replacements. It excludes the shared baseline.

## Shared workstation packages and policy

Keep the sections in `shared/workstation-common.yml` in build order. Hardware
and desktop packages come first, followed by x86-only tools and media
support. The workstation files install the display manager helper before
the admin tools and graphical login policy. Homebrew and Brave Origin follow.

Brave Origin comes from the vendor RPM repository. The workstation user tools
include a tmpfiles rule that recreates `/var/opt/brave.com` as a link to
`/usr/lib/opt/brave.com` on boot. This keeps Brave's expected `/opt` path
working with bootc deployments.

## GNOME layering

`shared/workstation-gnome.yml` installs GNOME, GDM, extensions and Software
integration. Alma 9 adds its settings, extensions and three managed app
replacements in `alma9/gnome.yml`. Fedora and Alma 10 use
`shared/workstation-gnome-modern.yml` for native applications. Alma 10 loads
`alma10/arm-gnome.yml` before those applications and applies its dconf
overrides from `alma10/gnome.yml` afterward.

## COSMIC layering

Configure the package source in `alma/cosmic.yml` or `fedora/cosmic.yml`
before loading `shared/workstation-cosmic.yml` for the session, greeter,
apps, panel applets, Storage daemon and installation checks. Alma images
apply [ARM prerequisites](arm-image-lanes.md) where applicable. Alma 9 also
needs [supplemental artwork](alma-drift.md) before its COSMIC source layer.

## KDE Plasma layering

KDE uses Fedora or the existing Alma EPEL and CRB repositories. Each desktop
transaction names individual RPMs and disables weak dependencies. The shared
workstation tools and managed Flatpaks stay in place. Dolphin, Konsole, Ark,
KWrite, KCalc and Spectacle cover everyday tasks. Discover uses the Flatpak
backend. Gwenview, Haruna, ISO Image Writer, Kamoso and Okular
use the managed Flathub remote.

Load `alma9/kde.yml` for Plasma 5 or `shared/workstation-kde-modern.yml` for
Plasma 6 before `shared/workstation-kde.yml`. EPEL 9 splits the Wayland session
and compositor into separate packages. The common layer adds SDDM with KWin,
the shell, settings, device controls and the `kde/shared` marker. The same
layer checks the vendor portal selection and installs the GTK settings fallback.

## NVIDIA workstation extras

`alma/nvidia-workstation.yml` and `fedora/nvidia-workstation.yml` select
the display packages and kernel arguments for each distro family. Alma 9
NVIDIA workstations include the Alma layer from `alma9/nvidia-workstation.yml`
and add the EPEL `libva-nvidia-driver` backend there. Servers omit these extras.

Shared media runtime packages stay in `shared/workstation-common.yml`.
Alma 9 adds `libva-utils` in `alma9/workstation.yml` because EPEL 9 provides
`vainfo` there.

## Display-manager ownership across rebases

`/usr/share/current/workstation/desktop.env` remains the destination image's
family marker. The shared helper validates the marker, packaged unit, greeter
configuration and session entry before modifying persistent selection.

A small systemd generator delegates to that helper before units are loaded. Its
`generator.early` output selects the native destination unit and graphical
default target, overriding stale managed aliases/masks in `/etc`, and masks only
the competing managed units. The selected manager requires and follows the
oneshot reconciliation service. That service repairs persistent enablement and
verifies the alias resolves to the expected vendor unit. It stays active after
success, so another dependency cannot rerun reconciliation during the same boot.
There are no asynchronous service start/stop calls or mid-reconciliation reloads.
The ordinary graphical target starts the selected manager after successful repair.

An old manager in `graphical.target.requires` or `multi-user.target.requires`
can block the entire transaction when that manager is masked. The generator
shadows those managed dependency links in its early output. Once the new alias
is verified, the service removes the stale links from `/etc/systemd/system`,
even if the previous package is gone.

KDE uses `sddm.service` and the Wayland session in `plasma.desktop`.
GNOME uses `gdm.service`. COSMIC uses `cosmic-greeter.service` with
`/etc/greetd/cosmic-greeter.toml` on Fedora, Alma 9 and Alma 10. Generic
`greetd.service` is never the fallback. Native COSMIC PAM under `/usr/lib/pam.d`
is accepted, with administrator `/etc/pam.d` precedence and no PAM rewrites.
The helper retires an old override only when its first line is Current's exact
ownership marker and the native vendor stack exists. This lets vendor PAM
updates take effect without deleting administrator overrides or symlinks.

The policy owns the four managed units' masks/enablement, display-manager alias
and graphical default. It does not remove arbitrary services or write user
session preferences. Regular administrator unit replacements and aliases to
unrelated managers are rejected with an opt-out diagnostic. Drop-ins and other
configuration remain administrator-owned; changing native commands or desktop
ownership requires the explicit opt-out below.

Create `/etc/current/workstation-dm-unmanaged` to take ownership of login-manager
selection. Both generator and helper then leave state untouched. Run
`systemctl daemon-reload` after creating/removing that marker, outside an active
reconciliation, and configure/start the desired manager yourself. Opting back in
requires a reboot for the normal first-boot policy. This is a single ownership
opt-out, not a desktop configuration framework.

See [rebase qualification](workstation-rebase-qualification.md) for package
evidence, session persistence analysis, contamination tests and pending release gates.

## ARM candidates

The same workstation reconciliation and desktop layers apply to ARM64. CPU
architecture is selected before role in CI, while the destination desktop marker
retains its existing contract. Intel microcode/thermald are installed only for
x86_64, and shared ROCm source/install layers execute only on x64. See
[ARM image candidates](arm-image-lanes.md) for the initial lane set and pending
build/boot qualification.
