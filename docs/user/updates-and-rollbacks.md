# Updates And Rollbacks

Current keeps updates explicit.

## Updates

Use the Current project wrapper to update managed system Flatpaks, remove unused system Flatpak refs, and stage an OS image update:

```bash
current update-system
```

If you only want to stage the OS image update, use plain `bootc`:

```bash
sudo bootc upgrade
```

To remove unused, unpinned system Flatpak refs:

```bash
current clean-system
```

`current clean-system` is an alias for `current flatpak-clean-system`. Cleanup preserves administrator pins and runtimes still required by apps, even when EOL. It never clears runtime pins automatically.

`current update-system` runs system Flatpak maintenance and `bootc upgrade` independently. It prints each result and exits nonzero if either fails. A successful bootc command can mean the image was already current; reboot activates an update only if one was staged.

`current update-all` attempts system, user, Podman, and firmware categories even if an earlier category fails. Its final summary retains each category's failure and returns nonzero if any failed.

Current disables the stock `bootc-fetch-apply-updates` timer and service. Updates are downloaded and applied when you choose, then activated on reboot.

## Rebase

To switch roles, environments, distro lanes, or driver lanes:

```bash
current rebase
```

The picker compares the stable inventory with the catalogue installed on your
machine. It applies the same UEFI, architecture, CPU, graphics and Secure Boot
checks as first-boot setup. Review the detected driver and any warnings before
confirming. Unknown GPUs may require manual selection of a standard image.
Finish any pending first-boot setup, staged deployment or rollback before rebasing.

Current checks the native image metadata and signing policy, stages the immutable
digest, then verifies the staged deployment. Reboot when ready. If verification
fails, inspect `sudo bootc status` before rebooting.

On versions of [bootc supporting `switch --target-imgref`](https://bootc.dev/bootc/man/bootc-switch.8.html),
the picker records the shared `:latest` reference for subsequent upgrades.
On older versions it warns you before staging a pinned image. While pinned,
run `current rebase` again to choose a newer digest. A normal `bootc upgrade`
cannot advance a digest pin.

Workstation images re-apply the expected display manager on boot after a switch to repair stale `display-manager.service` links.

## Rollback

If a new deployment is not what you want, use normal `bootc` rollback flow:

```bash
sudo bootc rollback
```

Then reboot into the previous deployment.

## User-space updates

`current update-user` refreshes user Flatpaks, Homebrew when present on workstation images, and Distrobox containers.

## Workstation desktop ownership

The destination image selects GDM for GNOME, COSMIC greeter for COSMIC or
SDDM for KDE Plasma. Current repairs stale managed masks,
aliases and enablement before graphical login starts. It preserves user homes,
dconf, AccountsService, COSMIC and SDDM preferences. A failure is recorded in
`journalctl -b -u current-workstation-dm-apply.service`; native greeter startup
failures are recorded in that manager's own journal.

Administrators who manage login-manager selection themselves can opt out:

```bash
sudo mkdir -p /etc/current
sudo touch /etc/current/workstation-dm-unmanaged
sudo systemctl daemon-reload
```

After opting out, configure your own manager and default target. Current stops
repairing their selection. Remove the marker and reboot to restore Current's
ownership. Ordinary workstation rebases do not require this opt-out or manual
`systemctl` repair commands. Booted convergence qualification is tracked in the
[maintainer procedure](../maintainers/workstation-rebase-qualification.md).
