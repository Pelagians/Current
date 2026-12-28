# Current initial setup (experimental)

The unified installer is under qualification. It installs a small Fedora-based
bootstrap through graphical Anaconda; it does not install a full desktop at that
stage. The [local Alma 10 installer](installer-iso.md) remains available. See the
[build architecture and test limits](../maintainers/unified-installer.md).

Discard older API 1 media. An Alma 9 test image removed the Fedora EFI
loader needed on the next boot. Use only API 2 candidates on disposable
test disks. Automatic EFI updates are deferred on a different bootloader
vendor. Check [how to maintain or recover the bootloader](../maintainers/unified-installer.md#firmware-ownership-across-distribution-changes).
New bootstrap and Alma candidates include a bootupd reader compatible with
Fedora 45. Already installed older deployments can still report a missing
`rpm_evr` after a Fedora 45 update. Check `rpm -q bootupd` and
`sudo bootupctl status`. Use a compatible Fedora deployment to service the
original Fedora loader. Leave the saved bootloader state intact.

**Keep Secure Boot enabled if your machine uses it.** The current unified
bootstrap uses Fedora's shim. With Secure Boot on, choose Fedora or automatic
selection. A signed AlmaLinux container can pass verification and still have
its kernel rejected by that shim. Current limits setup and rebase to the
managed EFI vendor whenever Secure Boot is enabled or cannot be read. It
stops if it cannot identify the owner. Check `sudo current setup plan`,
`sudo bootupctl status` and `sudo efibootmgr -v` before proceeding. A different
active loader, custom keys or a shared EFI partition needs separate review.

Earlier API 2 builds lack this check. If GRUB reports `bad shim signature`,
select the previous known-good Fedora deployment in the boot menu.
Check `sudo bootc status` and `sudo current setup status`. A one-time menu
choice does not repair the default entry. Confirm the next boot target
before rebooting. Keep the working deployment and EFI files intact. Do not
retry a rejected kernel or disable verification. See the
[recovery evidence](../maintainers/unified-installer.md#secure-boot-and-arm64-uefi).

Keep the default XFS layout. Current disables
parent pointers and atomic extent exchange so AlmaLinux 9 can mount the
filesystem and inspect it with its repair tools. Older draft ISOs with those
features enabled are unsuitable for AlmaLinux 9. Separate home partitions,
encryption and corruption recovery still need testing.

See the [current qualification record](../maintainers/unified-installer.md#secure-boot-and-arm64-uefi)
for the tested ISO and image revisions. Previous server and workstation VM
results apply to their recorded images. They do not establish that a newer
Fedora or AlmaLinux build can boot or roll back on your machine.

If an earlier COSMIC image has an empty language page, use a console login to
inspect the journal and `sudo bootc status`, then recover through the prior
boot-menu deployment if needed. Do not create the native first-run completion
marker or reset your home to bypass the failure.

The added installer relabel hook excludes reused homes. Earlier draft installs
with incorrect labels need administrator review; use a fresh disposable install
for qualification. There is no automatic recursive repair of existing homes.

In Anaconda choose storage, timezone, networking and an administrator account.
The default root filesystem is XFS; Btrfs is excluded because the selected system
may be AlmaLinux. The installer rejects Btrfs assigned to the installation, including
separate home/data mount points. A disposable VM test verified the explicit
rejection with Begin Installation disabled and an entirely unallocated disk.
Unused existing volumes are not installation targets.
Root login is locked. After reboot, log in
on the local console with the account you created. Setup opens after normal
administrator authentication. It never uses root autologin. SSH remains enabled;
setup does not automatically launch in an SSH login.

Start or resume manually:

```bash
sudo current setup
```

Choose AlmaLinux 10, Fedora, AlmaLinux 9 or automatic recommendation; then server
or workstation, then GNOME, COSMIC or KDE Plasma for a workstation. Menus accept numbers and
Enter, without requiring a mouse or terminal graphics. `q`, Ctrl-D or Ctrl-C
returns to your shell. Use `nmtui` to configure networking if needed.

The review shows hardware, distribution, role, desktop, driver, exact image tag,
compatibility reasons and warnings. You can select another eligible image. Known
architecture, CPU and driver incompatibilities cannot be overridden. Unknown graphics hardware gets an
explicit manual fallback. See [how Current filters GPU drivers](choose-an-image.md#4-pick-a-driver-lane-if-the-distro-lane-supports-one).
Apple Silicon/Asahi is unsupported.

Nothing is staged until you confirm. Setup checks registry metadata, resolves the
native immutable digest and requires Current's image-signing policy. Failed
networking or staging offers retry with your existing selection. It preserves
your current bootc deployment and does not reboot automatically.

When staging succeeds, reboot when ready:

```bash
sudo systemctl reboot
```

After the destination boots, verify networking and your intended login/desktop,
then run `sudo current setup` to accept completion. A successful switch command
alone does not complete setup. Completed destinations skip the questionnaire.
If you roll back to the original bootstrap, sign in locally or run `sudo current setup`.
Choose whether to restart. Declining or leaving the new questionnaire keeps the
previous completion receipt. Setup refuses a mismatched bootstrap or pending deployment.

After setup is complete, run `current rebase` to choose another system.
The picker filters the published list by the installed inventory, native
architecture, CPU and graphics support. Check the image, digest and warnings
before confirming. Use `sudo bootc status` to inspect the pending deployment.
After the switch, check the desktop login, networking and your files before
staging another image. If the new system fails, choose the previous deployment
in the boot menu or use `sudo bootc rollback` and reboot. Shared user data
and changes under `/var` do not roll back with the operating system.

For PR testing, once the branch has published the verified shared images,
select the test channel during bootstrap setup.

```bash
sudo current setup --channel br-codex_unified-installer
```

This requires successful candidate builds and publication. Pre-feature `latest`
images are rejected. All transitions currently remain experimental, including
Fedora-to-Alma rebases with Secure Boot off and generic ARM64 UEFI. Successful builds do not establish
boot or GPU compatibility. Keep installation tests on disposable disks/VMs.

Preview selection without writing state or contacting a registry:

```bash
current setup --dry-run
current setup plan --distribution auto --role workstation --desktop kde
```

The second command prints JSON for frontends and diagnostic tools. Developers can
run a synthetic fixture from the repository without installing anything:

```bash
PYTHONPATH=files/setup/usr/lib python3 -m current_setup.cli plan \
  --fixture scripts/tests/fixtures/setup/intel-uefi.json \
  --matrix files/base/runtime/usr/share/current/image-matrix.tsv \
  --compatibility files/setup/usr/share/current/setup-compatibility.json
```

If something fails, inspect `sudo current setup status` and `sudo bootc status`.
Use the previous boot-menu deployment if the destination cannot boot; from a
working destination `sudo bootc rollback` stages the prior deployment, followed
by an explicit reboot. Keep `/var/lib/current/setup/state.json` and the journal
for diagnosis. See the [recovery procedure](../maintainers/unified-installer.md#trust-state-and-recovery).

Setup leaves the destination pinned to a digest. Normal automatic image updates
will not follow a moving tag until you deliberately select one with the ordinary
`current rebase` flow after qualification.
