# Workstation rebase qualification

This is a release gate for the shared display-manager reconciler. Unit tests do
not qualify a bootc image or a successful graphical login.

## Inspected package contracts (2026-09-30)

Binary RPMs were downloaded and their payloads extracted without installing them:

| Lane | Package | Source |
| --- | --- | --- |
| Fedora 44 | cosmic-greeter-1.8.0-3.fc44.x86_64 | Fedora updates repository |
| Alma 9 | cosmic-greeter-1.9.1-1.el9.x86_64 | ligenix/enterprise-cosmic, epel-9-x86_64 |
| Alma 10 | cosmic-greeter-1.9.1-1.el10.x86_64 | ligenix/enterprise-cosmic, rhel+epel-10-x86_64 |
| Fedora 44 ARM | cosmic-greeter-1.8.0-3.fc44.aarch64 | Native Fedora ARM COSMIC image build |
| Alma 10 ARM | cosmic-greeter-1.9.1-1.el10.aarch64 | ligenix/enterprise-cosmic, rhel+epel-10-aarch64 |

All inspected native `cosmic-greeter.service` files have the same contract:

```ini
[Unit]
After=systemd-user-sessions.service plymouth-quit-wait.service cosmic-greeter-daemon.service
After=getty@tty1.service ksmcon@tty1.service
Conflicts=getty@tty1.service kmscon@tty1.service
Wants=cosmic-greeter-daemon.service

[Service]
Type=simple
ExecStart=greetd --config /etc/greetd/cosmic-greeter.toml
IgnoreSIGPIPE=no
SendSIGHUP=yes
TimeoutStopSec=30s
KeyringMode=shared
Restart=always
RestartSec=1
StartLimitBurst=5
StartLimitInterval=30

[Install]
Alias=display-manager.service
```

GNOME package inspection also covered Alma 9 `gdm-40.1-44.el9_8` and
`gnome-session-wayland-session-40.1.1-11.el9`, plus Alma 10
`gdm-47.0-24.el10_2` and `gnome-session-wayland-session-46.0-11.el10`.
Fedora GDM uses `/usr/bin/gdm`; both Alma lanes use `/usr/sbin/gdm`.
The default session entry is `gnome.desktop` on all lanes, with the bare
`gnome-session` command on Alma 9 and `/usr/bin/gnome-session` on modern lanes.

The daemon is a D-Bus service with `ExecStart=/usr/bin/cosmic-greeter-daemon`.
The COSMIC session file is `/usr/share/wayland-sessions/cosmic.desktop`, with
`Exec=/usr/bin/start-cosmic` and `DesktopNames=COSMIC`. Native PAM is installed
at `/usr/lib/pam.d/cosmic-greeter` and already includes optional keyring unlock
and session startup. An administrator's `/etc/pam.d` override takes precedence.
An override carrying Current's exact generated ownership marker is retired only
after checking the vendor stack exists and successfully selecting the manager.
Unmarked administrator files and symlinks are preserved.

Generic `greetd.service` instead has `ExecStart=greetd` and uses
`/etc/greetd/config.toml`. It also declares the display-manager alias. Current
does not select that generic service or ship a competing generic configuration.

Package provenance: [Fedora packaging](https://src.fedoraproject.org/rpms/cosmic-greeter),
[Enterprise COSMIC repository](https://download.copr.fedorainfracloud.org/results/ligenix/enterprise-cosmic/).
The test fixtures snapshot these units; they do not replace vendor units in images.
Image contract checks fail if upstream changes the inspected command/config/session
contract, rather than guessing a new implementation at runtime.

## Session state investigation

GDM uses AccountsService session fields under `/var/lib/AccountsService/users`.
Older GDM versions also have `.dmrc` compatibility. Saved sessions must resolve to
an installed, usable session before GDM accepts them; its fallback is `gnome`.
See [GDM session selection](https://github.com/GNOME/gdm/blob/main/daemon/gdm-session.c)
and [account settings](https://github.com/GNOME/gdm/blob/main/daemon/gdm-session-settings.c).

COSMIC greeter independently stores a UID-keyed `last_session` map in
`/var/lib/cosmic-greeter/.config/cosmic/com.system76.CosmicGreeter/v1/users`
(with the packaged greeter account home and default XDG configuration paths).
It enumerates Wayland/X11 session desktop entries and remembers their displayed
names. Greetd itself does not choose that user's desktop: the greeter sends the
chosen session command. Greetd's `default_session` starts the greeter; an
administrator-configured `initial_session` can bypass it for automatic login.
See [COSMIC 1.8.0 selection](https://github.com/pop-os/cosmic-greeter/blob/epoch-1.8.0/src/greeter.rs)
and [configuration](https://github.com/pop-os/cosmic-greeter/blob/epoch-1.8.0/cosmic-greeter-config/src/lib.rs).

Thus ordinary GNOME login does not change COSMIC's saved session. GDM rejects an
uninstalled COSMIC session on a GNOME image. However, COSMIC 1.8.0/1.9.1 source
accepts a saved session name without checking availability, and its start path
has a `todo!` for an unavailable name. A previously chosen GNOME session in
COSMIC greeter, a previously chosen Plasma session there, a local
`/usr/local/share/*sessions` entry, a GDM override, or a
custom greetd automatic-login command needs separate qualification. This is a
source-level risk, not a reproduced booted Current failure. No session-state
rewrite is included. AccountsService, COSMIC and SDDM preferences, dconf and user
homes are preserved. Do not claim session qualification from the helper tests.

If the booted test reproduces the risk, capture the installed package versions,
installed session entries, greeter's saved session and journal before adding a
narrow session-selection fix. Retain valid per-desktop choices and the original
state as evidence; do not delete an entire config tree.

## KDE package checks

The x86_64 and aarch64 SDDM RPMs from EPEL 9, EPEL 10 and Fedora 45 provide `sddm.service` with
`ExecStart=/usr/bin/sddm` and `Alias=display-manager.service`.
The offline helper check covered SDDM 0.20.0 on EPEL 9 and 0.21.0 on
EPEL 10 and Fedora 45. It checks both PAM stacks, the greeter, SDDM helpers,
`/etc/sddm/wayland-session` and the KWin command shipped by
`sddm-wayland-plasma`. The packages supply sysusers and tmpfiles rules for
the greeter account and its state directory. The
`plasma.desktop` entry sets `DesktopNames=KDE` and runs
`/usr/libexec/plasma-dbus-run-session-if-needed /usr/bin/startplasma-wayland`.
The fixture uses the EPEL service unit. Package inspection and offline tests
leave graphical login, portal and hardware qualification pending.

On startup, SDDM [0.20](https://github.com/sddm/sddm/blob/v0.20.0/src/greeter/SessionModel.cpp)
and [0.21](https://github.com/sddm/sddm/blob/v0.21.0/src/greeter/SessionModel.cpp)
start with session index zero and select the remembered filename only if it
matches an available entry. Both check for `/dev/dri` before enumerating
Wayland sessions. Preserve `/var/lib/sddm/state.conf` and check the available
session entries and graphics devices if Plasma is missing from the greeter.

## Booted procedure

Use disposable bootc machines with a visible console. Use GNOME, COSMIC and KDE Plasma
images built from the same candidate commit, on the same distro/driver lane.
Record immutable image digests and the commit. Repeat across Fedora, Alma 9 and
Alma 10 supported workstation lanes; driver-specific display qualification
belongs on suitable hardware. A generic VM cannot qualify NVIDIA rendering.

Create one normal test account, give it GNOME, COSMIC and KDE Plasma preferences, and place a
sentinel file in its home. Save hashes of that file and the chosen preference
files. Preserve the same disk, user UID, home, AccountsService state and `/etc`
throughout each sequence. Do not reinstall or wipe state between switches.

1. Fresh GNOME boot: record the greeter, log in without choosing a different
   session, and run the checks below from that graphical session.
2. Fresh COSMIC boot on a separate disk: repeat the same checks.
3. On the first disk, run `sudo bootc switch <cosmic-candidate-ref>` and reboot.
   Repeat with `<gnome-candidate-ref>`, then `<cosmic-candidate-ref>`.
4. On the COSMIC-first disk, switch to GNOME and reboot.
5. Boot KDE on a fresh disk. Check SDDM, Plasma Wayland login, Dolphin,
   Konsole, the Flatpak file chooser and screen sharing. Switch to GNOME,
   back to KDE, then COSMIC and back to KDE. Check each boot and preserve
   `/var/lib/sddm/state.conf` for comparison.
6. Repeat the sequence with deliberately contaminated state, as described below.
7. Verify the sentinel and per-desktop preferences, log out/back in, and reboot
   the same destination again to check idempotence.

Use `current rebase` with a candidate matrix/registry when testing the picker;
plain `bootc switch` is useful for exact candidate digest references.

For every destination boot, capture:

```bash
systemctl get-default
systemctl status current-workstation-dm-apply.service
systemctl status display-manager.service
systemctl is-enabled gdm.service
systemctl is-enabled cosmic-greeter.service
systemctl is-enabled greetd.service
systemctl is-enabled sddm.service
readlink -f /etc/systemd/system/display-manager.service
bash scripts/qualify-workstation-boot.sh
```

The qualification script is read-only and must run on the **test machine**.
`--system-only` can collect ownership checks from a TTY/SSH session, but leaves
login/session qualification pending. Keep its output with screenshots or a
console recording showing the intended greeter and successful login. Also
capture `systemctl show` for the relevant units with `Wants`, `Requires`,
`After`, `Before`, `Conflicts`, `FragmentPath` and `DropInPaths`. The selected unit
must require and follow the successful helper, and all competitors must be
inactive. Inspect `/run/systemd/generator.early` to confirm early ownership.
For KDE the script also requires a Wayland login according to logind.

After each switch, wait for `system-flatpak-setup.service` to finish. Save its
journal and `current flatpak-status` alongside the login checks. Compare the
system apps with the destination's shared and desktop defaults, including
the extra Alma 9 GNOME list. Verify that Papers and File Roller survive the
GNOME to COSMIC switch, retire on KDE and return on rollback. Confirm a
separate user app and an unrelated admin app stay installed throughout.

## Deliberately contaminated state

Only run these setup commands in a disposable qualification machine after
staging the destination image and immediately before reboot. These are test
inputs, not repair instructions:

```bash
# GNOME to KDE. Substitute gdm, cosmic-greeter or sddm for other switches.
old=gdm.service
destination=sddm.service
sudo mkdir -p /etc/systemd/system/graphical.target.{wants,requires}
sudo ln -sfn "/usr/lib/systemd/system/$old" /etc/systemd/system/display-manager.service
sudo ln -sfn "/usr/lib/systemd/system/$old" "/etc/systemd/system/graphical.target.requires/$old"
sudo ln -sfn /usr/lib/systemd/system/greetd.service /etc/systemd/system/graphical.target.wants/greetd.service
sudo ln -sfn /dev/null "/etc/systemd/system/$destination"
```

Test each contamination alone and all together. Also test a dangling old alias
by pointing it to a managed service absent from the destination. No `systemctl`
repair is allowed after the destination boots.

For session investigation, first select GNOME explicitly in a COSMIC greeter
that legitimately offers it (such as an administrator-installed extra session),
record the saved state, then repeat the ordinary image switch sequence. Do not
add both complete desktop stacks to Current recipes just to create this case.
Test missing-session fallback and returning to each desktop's valid prior
choice. An opt-out test should separately demonstrate that administrator state
is untouched; it is not an ordinary Current ownership pass.

## Results and release gate

All six directed switches between GNOME, COSMIC and KDE pass offline with the
previous unit and session removed, persistent `/etc` and `/var`, and a second
reconciliation on the same destination. Tests use real offline `systemctl`
and preserve home, AccountsService and both greeters' preference fixtures.
`systemd-analyze verify` accepts all three destination transactions and detects
the blocked boot when the early override for a stale requirement is removed.
Failed selection restores the previous alias and mask before dependency cleanup.

Booted results: **pending**. No disposable bootc workstation was available during
implementation. The native Fedora ARM COSMIC full build passed its greeter
contract checks. A disposable container from that image also repaired all three
contaminations together, passed idempotence and verified the installed unit graph
without an ordering cycle. Its Wayland session directory contains only
`cosmic.desktop`. See [ARM build results](arm-image-lanes.md).

Successful image build/publication results are linked in the ARM build results.
Booted visual greeter/login/session checks must be attached before claiming the
requested rebase convergence is qualified.
