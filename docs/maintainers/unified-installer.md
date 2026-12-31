# Unified installer (draft qualification)

## Integration with stable at `cb0632b4`

The 32 destination recipes use the consolidated layers, native Chunkah builds
and one matrix per architecture. Each includes setup, the shutdown initramfs
link and the signing policy. Alma destinations and the Fedora 44 bootstrap
use separate native bootupd build stages. The bootstrap uses the same offline
unit checks for networking, SSH and the masked automatic update units.
The [local Alma 10 build](../user/installer-iso.md) remains available after
stable retired its dedicated CI workflow.

[Both native ISO jobs](https://github.com/Pelagians/Current/actions/runs/52332472495)
failed when Quay stopped serving the previous Fedora 44 index. The replacement
`44.20261228.0` index is
`sha256:39b7a29ef1219d72e66896a2f38c35ecb20f087484b85a32953e48dd76e857d2`.
Both Linux child digests and their bootc version labels were checked. If a
pin disappears again, verify both architectures and update the bootstrap
recipe, runtime Containerfile and ISO wrapper together. Keep builds pinned.

The boot and rollback results below apply to the recorded revisions. Repeat
the installed tests with matching ISO and destination receipts before
qualifying the consolidated images.

## Secure Boot and ARM64 UEFI

[Rebuilt media](https://github.com/Pelagians/Current/actions/runs/52157276030)
used `234c704692b0f491db8b381e7d883a6f8142d2df`. The
[previous attempt](https://github.com/Pelagians/Current/actions/runs/52157077202)
could no longer pull the pinned Fedora 44 manifest. That bootstrap and
installer runtime used the same verified Fedora 44
index `sha256:d6a3a35f951dd507888bb4d52c3f131f585b42b0f9b493cdbfd65c9c64101cb8`.
The bootstrap payloads passed independent Cosign verification.

| ISO | SHA-256 of ISO |
| --- | --- |
| [x86_64](https://github.com/Pelagians/Current/actions/runs/52157276030/artifacts/17996071725) | `59b4d0b06b530335240ab41b0faea8cf9034bf504e2d308f204173c82025ec98` |
| [aarch64](https://github.com/Pelagians/Current/actions/runs/52157276030/artifacts/17996265061) | `d1ed029f49b7064ac504eb4cfa9c229dd935ccf04b6e4d990c46ed2f7d0c2302` |

[PR publication](https://github.com/Pelagians/Current/actions/runs/52157074855/job/161315592883)
used `d42586280e129e0dd8a3f1b3b7dd6308e87fd22b`. Independent registry
inspection matched all 32 shared indexes, 60 native children and 28 ARM
aliases against the build receipts. Use the shared PR channel while it
matches this revision. The immutable test references were resolved from
`br-codex_unified-installer-run-52157074855-1-<arch>-<version>` using
`amd64` or `arm64` and `45`, `10` or `9`. The VM receipts include the actual
digests. Stable tags were untouched.

### x86_64 OVMF results

| Secure Boot | Scenario | Result |
| --- | --- | --- |
| On | XFS bootstrap, pause and reboot | [Passed](https://github.com/Pelagians/Current/actions/runs/52161556912) |
| On | Fedora 45 server, rollback to bootstrap | [Passed](https://github.com/Pelagians/Current/actions/runs/52163096982) |
| On | Fedora 45 GNOME to KDE, reboot, GNOME rollback, signed bootstrap recovery | [Passed](https://github.com/Pelagians/Current/actions/runs/52165757700) |
| Off | Fedora 45 server to Alma 9, reboot, Fedora rollback, signed bootstrap recovery | [Passed](https://github.com/Pelagians/Current/actions/runs/52163098082) |
| Off | Btrfs rejection before allocation | [Passed](https://github.com/Pelagians/Current/actions/runs/52159864927) |

These KVM guests used the original graphical ISO, followed by an automated
graphical install on a blank virtual disk. The four installed flows passed
17 installed boots and 13 shutdowns, with boot entry `0007` retained.
Booted destinations matched signed native digests. Every enrolled guest
reported kernel integrity lockdown including Anaconda and rollback.
The installed policy rejected both Alma targets on the bootstrap and
after Fedora setup completion. Harness `bb96bd48` used the existing bootc
parser after the [first probe](https://github.com/Pelagians/Current/actions/runs/52159864485)
failed parsing status. Workstation harness `0e1d6693` also checked the
graphical Anaconda log. The Btrfs control used `8267867d`.

Retests at `1cfd5e8d` passed the [enrolled server](https://github.com/Pelagians/Current/actions/runs/52200991361),
[enrolled GNOME to KDE](https://github.com/Pelagians/Current/actions/runs/52200993156)
and [unenrolled Fedora to Alma 9](https://github.com/Pelagians/Current/actions/runs/52200992239)
routes. These three guests passed 15 installed boots and 12 shutdowns,
including explicit checks of both boot mounts and independent signature
verification. The original Anaconda welcome screen and four desktop
screenshots were reviewed against the login receipts.

Harness `5dc63da0` also passed an [enrolled Fedora 45 server rebase](https://github.com/Pelagians/Current/actions/runs/52203983866)
between two signed PR revisions. The guest booted the older native digest
twice, rolled back to the exact newer digest, then returned to the signed
bootstrap. EFI entry `0007` and integrity lockdown persisted over all
six installed boots. All five shutdowns passed.

### ARM64 AAVMF results

#### Native KVM

Four fresh AAVMF server installations passed 21 installed boots and
17 shutdowns. All used automated graphical Anaconda, XFS, the default
device timeout and authenticated console setup. Each rebase included a
second destination boot, rollback to the exact source digest and signed
bootstrap recovery. No ARM desktop login or physical board is covered.
The local receipts are identified by the SHA-256 of each redacted
`result.json`. These runs were separate from GitHub Actions.

| Secure Boot | Route | Harness | Local receipt SHA-256 |
| --- | --- | --- | --- |
| On | Fedora 45 → bootstrap rollback | `1cfd5e8d` | `50dad2fa94391541755bd49c8cab6bac1d0383eb3261f2ff4468bac90c7a215f` |
| Off | Fedora 45 → Alma 9 → Fedora 45 | `1cfd5e8d` | `56958eeaa969ab2c99fe83060f36e0ef05961309e319956a1c2b0a90372c2cbf` |
| On | Two signed Fedora 45 revisions and rollback | `5dc63da0` | `4f8b963458320719463c1f12b0b7933a5cbe22f447ff926d9d6169a9743c9ca8` |
| Off | Alma 10 → Fedora 45 → Alma 10 | `5dc63da0` | `dcfc93541afd17510312889176e8325abcf01cee20f57ad365d6274534719799` |

In the first enrolled run the serial console showed both `/boot` and
`/boot/efi` mounted before login. Authenticated setup could pause, recover
from a disconnected NIC, retry the same choice and stage the signed Fedora
45 server. Both before setup and after acceptance the installed policy
blocked both Alma kernels. The destination retained the account, home
sentinel, network and enforcing SELinux. Rollback restored the original
deployment and the wizard offered recovery without losing acceptance.

| Stage | Kernel | Installed EFI state |
| --- | --- | --- |
| Installer and bootstrap | `7.3.11-200.fc44.aarch64` | Installer from CD, then Fedora `0003`, GRUB `2.12-67.fc44` |
| Fedora server | `7.3.11-300.fc45.aarch64` | Fedora `0003`, GRUB `2.12-84.fc45` |
| Bootstrap rollback | `7.3.11-200.fc44.aarch64` | Same entry and updated GRUB, read by `bootupd-0.3.2-1.fc44.current1` |

All four distinct kernel boots reported SecureBoot on, SetupMode off,
no shim opt-out and integrity lockdown. Both installed shutdowns reached
the initramfs and unmounted the old root. Cosign verified the bootstrap
and Fedora references. Rollback restored the original embedded manifest. These are the SHA-256 identities used for the checks.

| ARM64 artifact | Digest |
| --- | --- |
| Signed bootstrap pin | `d1c6b61bcd15a2291e4830f1caf4a8cbd2855d52cfb953e0b1acb5934b7ef3e7` |
| Embedded bootstrap manifest | `24d06fb8849dbee45c774ece18dc4d0042ce10fa39724beb9f15c152c4b3cebc` |
| Fedora 45 server | `e7c10e0170e510e7f4aeda9729f44584bd43c9809e2e7c466c2fc31c93bb3ee8` |

With Secure Boot off, the unmodified ISO showed the language chooser at
135 seconds. A separate automated install passed Fedora 45 → Alma 9 →
Fedora 45, including two boots of `5.14.0-741.38.1.el9_9.aarch64`,
the exact source digest after rollback and signed recovery to the embedded
bootstrap. The Alma 9 server digest was
`sha256:f8b78c5cef20f5e603e90e2a21d8424d745b546f154183a3663a03ce34357276`.
All six installed boots retained EFI entry `0003`. All five shutdowns
reached the initramfs and unmounted the old root. The recovered Fedora
reader verified 24 journal archives. EL9 logged a missing
`sys-fs-fuse-connections.mount` request. FUSE workloads remain untested.

The reverse vendor direction passed with Secure Boot off. Alma 10
`6.12.0-264.29.1.el10_3.aarch64` booted from
`sha256:57ae720dd5b809649fe7b1f9303913653fee12d3dfe7107d1f314c83980146d3`.
After two Fedora 45 boots and rollback, Alma 10's
`bootupd-0.2.35-1.el10_2.current1` read the updated GRUB
`2.12-84.fc45` state on the same entry. The final bootstrap verified
18 archives. Neither cross-vendor run establishes Secure Boot support.

Installed serial logs include temporary busy mounts during early Fedora
teardown of `/etc` and `/run/shutdown/mounts`. Each shutdown subsequently
unmounted the XFS root without final device-mapper failures. Logs also
contain unmapped SELinux contexts during image transitions. No installed
serial log showed an AVC denial. These checks do not cover every service
or establish warning-free boots.

Unenrolled media GRUB reported missing `efi_uga`, `video_bochs` and
`video_cirrus` modules before the menu. The [upstream ISO template](https://github.com/osbuild/osbuild/blob/main/stages/org.osbuild.grub2.iso)
tries these video modules after EFI GOP. Graphical Anaconda still started.
Keep this visible during physical display tests. Do not add x86 modules
to ARM media or change the signed boot chain to suppress the messages.

The local harness used QEMU 10.2.2, four host vCPUs, a monitored sparse
disk with discard and private socket paths. The two runs on `1cfd5e8d`
used 2304 MiB RAM. Multi-image runs also trimmed free space within the
guest and used compression on the disposable disk file. Installed storage remained
XFS with an EFI system partition. Firmware hashes matched the CI AAVMF
files. The local runner used the Tesseract library for GRUB recognition.
A resource monitor enforced a host memory and disk reserve. Default ISO
screenshots in the first enrolled run showed an inactive display through
180 seconds. The automated boot separately showed Anaconda deploying
the payload. With identical firmware and ISO, the next enrolled KVM
run showed the default welcome screen at 135 seconds. Its screenshot
matched the unenrolled run byte for byte. The first inactive display
remains unexplained. A successful automated install alone cannot prove
the default graphical boot.

The enrolled **server rebase** at `5dc63da0` passed with the same
revision pair as x86_64. The guest booted the earlier digest twice,
rolled back to the exact newer Fedora digest and recovered to the signed
bootstrap. All six installed boots retained entry `0003` and integrity
lockdown. All five shutdowns and 20 final archive checks passed.
Both versions use `7.3.11-300.fc45.aarch64`. This exercises deployment
changes within a trusted kernel family. It does not qualify a kernel
vendor change.

To reproduce the enrolled pair, set `secure_boot=true`, use
`rebase-locale-flow` and select `fedora` for both distributions.
Use `arm64` for `<arch>` on ARM and `amd64` on x86_64.

| Input | Value |
| --- | --- |
| `channel` | `br-codex_unified-installer-run-52157074855-1-<arch>-45` |
| `image_revision` | `d42586280e129e0dd8a3f1b3b7dd6308e87fd22b` |
| `target_channel` | `br-codex_unified-installer-run-52073768174-1-<arch>-45` |
| `target_revision` | `83dc597a0f15adde05dc9f4eb7a9c1cba14c02ff` |
| Earlier ARM64 child | `sha256:effc7e25aa21a2f9ccd65b01467352058eb514070b08aa3bc0175c3e1b0d0ecc` |

The [older image](https://github.com/Pelagians/Current/actions/runs/52073768174)
predates the cross-vendor guard. Use it only in a disposable guest.
The guard was exercised on the current bootstrap and current Fedora
deployment before rebasing. Local runs of `5dc63da0` used 2048 MiB
for graphical installation and 1536 MiB after media removal. They
matched separately reviewed default-boot frames to the same ISO and
firmware hashes. Three memory reserve stops and an abandoned file-backed
RAM trial with high disk I/O are excluded from the results.

#### Software emulation on native ARM runners

The [unaltered ARM ISO](https://github.com/Pelagians/Current/actions/runs/52165007077)
displayed the Anaconda welcome screen at 960 seconds. The second boot
reached graphical SummaryHub and post-install with Secure Boot on,
SetupMode off and integrity lockdown on kernel `7.3.11-200.fc44.aarch64`.
The storage log showed XFS `-nparent=0 -iexchange=0` on root and /boot.
At the installer reset AAVMF selected Boot0001 (the installation CD) again
despite `reboot --eject`. This failed the installed login check.

Earlier four-vCPU TCG runs timed out with and without enrollment. The
single Neoverse N1 profile captured Anaconda and disk writes. [One guest](https://github.com/Pelagians/Current/actions/runs/52165651741)
was still deploying the payload after 90 minutes. The harness allows more
time for emulation and [graphical startup](https://anaconda-installer.readthedocs.io/en/latest/user-guide/boot-options.html#inst-xtimeout).
Only the automated boot gets the extra timeout. The ARM guest exits QEMU
on installer reset, checks post-install and clean reboot evidence and
starts again without the CD, preserving NVRAM, disk and PCI layout.

The next [enrolled](https://github.com/Pelagians/Current/actions/runs/52177975433)
and [unenrolled](https://github.com/Pelagians/Current/actions/runs/52177976552)
emulated guests both loaded `Boot0003` from `\EFI\fedora\shimaa64.efi`
and mounted the XFS root. Both then entered emergency mode. In the
enrolled guest, systemd began waiting for the two boot partitions at
88 seconds. Udev started around 128 seconds and the 45-second device
deadline expired around 133 seconds. Neither run reached setup.

From harness `1cfd5e8d`, automated ARM TCG runs allow
[180 seconds for devices](https://www.freedesktop.org/software/systemd/man/latest/kernel-command-line.html#systemd.default_device_timeout_sec=)
during Anaconda and on the disposable installed system. Checks require
both `/boot` and `/boot/efi` to be mounted. The original ISO, KVM
guests and shipped boot arguments retain the default timeout.

The longer device deadline allowed all three emulated installs to
reach authenticated setup. Each automated boot passed graphical
Anaconda and mounted both boot partitions. The results at `1cfd5e8d`
still failed qualification.

| Run | Last confirmed step | Failure |
| --- | --- | --- |
| [Enrolled Fedora](https://github.com/Pelagians/Current/actions/runs/52199450053) | Accepted Fedora server, both cross-vendor refusals | No rollback result within 120 seconds, bootstrap shutdown missed its initramfs |
| [Alma 10 to Fedora](https://github.com/Pelagians/Current/actions/runs/52199451102) | Second Fedora boot | No rollback result within 120 seconds, Fedora shutdown missed its initramfs |
| [Fedora to Alma 9](https://github.com/Pelagians/Current/actions/runs/52199450999) | Exact Fedora rollback and signed bootstrap recovery | Only three of five shutdowns unmounted the old root |

The installed journals show `dracut-shutdown.service` timing out during
restore. The enrolled guest recorded SIGABRT for `setfiles` while
restoring SELinux labels. The terminating system then reported a busy
device mapper. These guests also logged Fedora `pmcd` startup timeouts.
The original ISO screenshots from the slowest runs could still show
startup output at 960 seconds. Check default graphical boot separately.

At `593ac701` the harness gives only ARM TCG guests a per-boot
`dracut-shutdown.service` drop-in in `/run/systemd/system`. It reads back
the four-minute stop timeout before requesting reboot. A single
`bootc rollback` may take up to 900 seconds under ARM TCG. Never issue
a second rollback on an ambiguous result. The harness requires the
original signed boot identity and full shutdown checks. KVM, shipped
units and the ISO retain their original timeouts.

The [enrolled server retry](https://github.com/Pelagians/Current/actions/runs/52232876367)
passed three installed boots, both kernel vendor checks and two shutdowns.
The [Alma 10 to Fedora retry](https://github.com/Pelagians/Current/actions/runs/52234062595)
passed six installed boots, all five shutdowns, exact Alma 10 rollback
and bootstrap recovery with 20 verified archives. Both used `593ac701`.
The [Fedora to Alma 9 retry](https://github.com/Pelagians/Current/actions/runs/52237676327)
passed two Alma boots, exact Fedora rollback and four shutdown pivots.
The 340-minute command limit interrupted the final recovery shutdown.
That run is incomplete. An [unchanged repeat](https://github.com/Pelagians/Current/actions/runs/52290470996)
passed all six installed boots and five shutdowns, including signed
recovery and 27 verified journal archives. The Neoverse V3 host took
about 58 minutes from installer kernel start to reset. The previous
Neoverse N2 run took about 181 minutes for the same step.

Across the three successful emulated runs, independent checks matched
all 15 installed boots to the recorded images, verified signatures
on the native references and confirmed 12 shutdowns with no finalization
failures. Both successful N2 runs still showed console progress on the
default ISO at 960 seconds and logged Fedora `pmcd.service` timeouts.
The V3 repeat showed the welcome screen and no such timeout. The
automated graphical installs all reached SummaryHub. Keep performance
monitoring and unattended default graphical startup on slow hardware
open. The four local ARM KVM runs did not log these service timeouts.

### Why Current restricts the kernel vendor

Fedora shim and GRUB rejected the staged Alma kernels with
`bad shim signature` on enrolled x86_64 firmware. Signed OCI resolution,
staging and OSTree finalization had succeeded. This occurred on
[bootstrap to Alma 9](https://github.com/Pelagians/Current/actions/runs/52153862308),
[Fedora 45 to Alma 9](https://github.com/Pelagians/Current/actions/runs/52153209344)
and [Fedora 45 to Alma 10](https://github.com/Pelagians/Current/actions/runs/52153483627).
The signed [Fedora server](https://github.com/Pelagians/Current/actions/runs/52153207844)
and [GNOME to KDE](https://github.com/Pelagians/Current/actions/runs/52154036495)
controls booted, including rollback. These tests used ISO `eb476d38`
and shared images at `83dc597a`, before the new restriction.

Two diagnostic reruns used harness `5717202c` to select the previous GRUB
entry after the same rejection. Both runs correctly failed the transition.
[Direct setup](https://github.com/Pelagians/Current/actions/runs/52156657581)
recovered the exact bootstrap and recorded `recovery-required`.
[Installed rebase](https://github.com/Pelagians/Current/actions/runs/52156657074)
recovered the accepted Fedora 45 server digest and retained `complete`.
Both preserved the user, network, enforcing SELinux, EFI entry and kernel
lockdown. This proves a one-time manual boot only. Check the default entry
before restarting. The current harness fails immediately on shim rejection.

Since `d4258628`, the backend matches the target family to bootupd's
installed shim/GRUB pair whenever the global EFI SecureBoot variable is
enabled or unreadable. Unknown or ambiguous ownership blocks selection.
Explicit requests, saved selections and privileged staging paths use the
same rule. API 2 predates this guard. Test the installed command on both
the bootstrap and destination. The VM check requires Fedora to be eligible,
both Alma releases to be rejected for the correct reason and no pending
change to the next boot. The managed vendor is a conservative filter.
It cannot prove trust in any particular kernel, determine custom enrolled
keys or resolve a different active loader on a multiboot system. A future
cross-vendor solution needs an authenticated chain and recoverable EFI entry
for both deployments. Do not replace the source loader or bypass validation.

### Reproducing the firmware profiles

Set `architecture` to `x86_64` or `aarch64` in the disposable VM workflow.
Set `secure_boot=true` for pre-enrolled firmware. Use the default false for
the control with a blank variable store. The runner must be native.
[OVMF](https://packages.ubuntu.com/noble/all/ovmf/filelist) uses Q35 with
SMM and protected pflash. [AAVMF](https://packages.ubuntu.com/noble-updates/all/qemu-efi-aarch64/filelist)
uses the ARM virt machine with GICv3, PL011, USB input, a virtio SCSI CD
and a separate virtio block disk. Both keep a private variable store across
installed boots. ARM exercises guest enforcement without establishing
[secure-world protection of variable storage](https://www.qemu.org/docs/master/devel/uefi-vars).

Read `result.json` alongside each guest firmware log. The automated Anaconda
kernel and each installed boot must report the requested architecture and
SecureBoot flag. Enrolled runs also require SetupMode off, no shim opt-out
and an active integrity or confidentiality lockdown. The final journal probe
shares the recovery boot ID. Every other boot ID must be distinct. The
active BootCurrent entry must point to the installed Fedora shim. Firmware
filenames, a successful boot or an ISO checksum alone cannot establish this.

Physical qualification still needs stock vendor firmware and key databases,
dbx updates, key rotation and MOK/module tests, actual NVIDIA and hybrid
graphics, power cycles, storage and network devices, suspend and resume.
Test generic ARM64 board firmware, ACPI or device tree, storage, display
and peripherals separately. Apple Silicon/Asahi remains unsupported.

## Fedora 45 EFI state and Alma 10 welcome retest

[Both installer ISOs](https://github.com/Pelagians/Current/actions/runs/52063863303)
built from `eb476d381225c96b63e0a6b7da8e0bb409932fae`. The
[x86_64 ISO](https://github.com/Pelagians/Current/actions/runs/52063863303/artifacts/17958032950)
has SHA-256 `bdf684678f234ec407d82b9518d6909e60d647df894e338073f26b82c34c07a0`.
The [ARM ISO](https://github.com/Pelagians/Current/actions/runs/52063863303/artifacts/17958068155)
was built in the same run. See the newer firmware tests above. Both bootstrap payloads passed independent Cosign
verification. [Bootstrap resume](https://github.com/Pelagians/Current/actions/runs/52065629549)
passed on XFS. [Anaconda refused Btrfs](https://github.com/Pelagians/Current/actions/runs/52065633655)
with Begin Installation disabled and all 64 GiB of the guest disk unallocated.

[All 12 standard x86_64 images](https://github.com/Pelagians/Current/actions/runs/52067480660)
built from `83dc597a0f15adde05dc9f4eb7a9c1cba14c02ff`, also the VM harness
revision. The run-specific channels use `br-codex_unified-installer-run-52067480660-1-amd64-`
followed by `45`, `9` or `10`. All 12 native signatures verified independently.
Every booted source and target digest matched that run's receipt, including
the ordinary reboot and exact source rollback.

| Server source | Target | UEFI/KVM run |
| --- | --- | --- |
| Alma 9 | Fedora 45 | [52069277356](https://github.com/Pelagians/Current/actions/runs/52069277356) |
| Fedora 45 | Alma 9 | [52069277402](https://github.com/Pelagians/Current/actions/runs/52069277402) |
| Alma 10 | Fedora 45 | [52069726694](https://github.com/Pelagians/Current/actions/runs/52069726694) |
| Fedora 45 | Alma 10 | [52069725428](https://github.com/Pelagians/Current/actions/runs/52069725428) |

These four server and [seven workstation runs](workstation-rebase-qualification.md#alma-10-welcome-and-efi-retest)
passed 66 installed boots and 55 shutdowns on fresh XFS disks. Each guest
used authenticated setup, the installed `current rebase`, a normal target
reboot, `bootc rollback` and signed bootstrap recovery. All 184 archives
passed the final journal check. Nine guests applied a real Fedora 45 EFI
update from GRUB `1:2.12-67.fc44` to `1:2.12-84.fc45`. The other two stayed
on Fedora 44 EFI assets across both Alma deployments.

The [reader backport](#firmware-ownership-across-distribution-changes)
read the new `evr` state on five Alma 9, nine Alma 10 and nine recovery
bootstrap boots. The original shim and firmware entry persisted. After each
update the GRUB checksum and saved JSON remained identical through recovery.
Alma deferred foreign updates and Fedora completed automatic servicing.
Every native status probe passed with no failed updater unit. The additional
final journal probe on the recovery boot is excluded from boot counts.

The [initial build](https://github.com/Pelagians/Current/actions/runs/52062198619)
passed a [direct Fedora 45 server rollback](https://github.com/Pelagians/Current/actions/runs/52063895270)
on x86_64 using the earlier signed `cc3e16b1` destination. Its ARM builder
failed two upstream tests that hardcoded x86 RPM suffixes. After fixing
the test inputs, all eight targeted Rust checks passed for each native reader
in local aarch64 containers and x86_64 CI. The first [Alma builder attempt](https://github.com/Pelagians/Current/actions/runs/52066998766)
hit conflicts between BlueBuild prerequisites and minimal coreutils/curl.
The replacement uses pinned Alma bootc builders. The superseded run's
outstanding jobs were canceled by the replacement build.

These results cover standard images with Secure Boot off, automated Anaconda
answers and virtual hardware. For this earlier set of runs ARM boot, physical GPUs, Secure Boot on,
manually partitioned disks and recovery from an already damaged ESP remain
unqualified. Older media do not acquire the reader fix retroactively.

### Shared-channel retest after the repairs

The [full build](https://github.com/Pelagians/Current/actions/runs/52073768174)
at the same image revision, `83dc597a`, passed all 32 x86_64 and 28
aarch64 jobs. The [publication job](https://github.com/Pelagians/Current/actions/runs/52073768174/job/161038964556)
published to `br-codex_unified-installer`. Independent registry checks verified
all 32 index signatures, all 60 native digests and source revisions, and all
28 ARM aliases against this build's receipts. Stable tags were unchanged.

The x86_64 guests used the same ISO as the native tests. Its signed bootstrap
reference ends in
`sha256:2b13aba773697293eb3db741bdc20b1722f7f9741fff85d2ea2e4204b99f842a`.
The reserialized payload booted as
`sha256:31096113ed32064d490889ab8e51c52fa0126b532029cd9c8474157ac52489f3`.
The tests below used the published indexes for both selection and rebase.

The original [Alma 9 server → Fedora 45 attempt](https://github.com/Pelagians/Current/actions/runs/52090863843)
failed evidence validation on recovery. A kernel audit message split the
`adoptable` key in serial output. The service finished, the command returned
zero and the next status probe on that boot parsed correctly. This run stays
failed. From harness `4e7c4dbe` the guest uploads a separate
`<stage>-bootloader.log` with command, exit code, stdout and stderr for all
five probes. The harness rejects missing, reordered or malformed evidence.
Audit logging and both failed-unit checks remain enabled.

| Source | Target | Original harness | Separate bootloader evidence |
| --- | --- | --- | --- |
| Alma 9 server | Fedora 45 server | [Failed capture](https://github.com/Pelagians/Current/actions/runs/52090863843) | [52093384849](https://github.com/Pelagians/Current/actions/runs/52093384849) |
| Alma 10 COSMIC | Fedora GNOME | [52090863854](https://github.com/Pelagians/Current/actions/runs/52090863854) | [52093893112](https://github.com/Pelagians/Current/actions/runs/52093893112) |
| Fedora KDE | Alma 10 COSMIC | [52090863503](https://github.com/Pelagians/Current/actions/runs/52090863503) | [52094106919](https://github.com/Pelagians/Current/actions/runs/52094106919) |
| Fedora KDE | Alma 9 KDE | [52090865394](https://github.com/Pelagians/Current/actions/runs/52090865394) | [52093390576](https://github.com/Pelagians/Current/actions/runs/52093390576) |

Seven fresh installs passed, including all four repeats. The harness revision
changed from `83dc597a` to `4e7c4dbe81eed76ac3aa5777338c9160c520ece3`.
All seven used the expected signed x86_64 children through ordinary reboot
and exact rollback. Each applied the Fedora 45 EFI update, retained the
active shim and GRUB checksums after the update, and returned to the
installed bootstrap. The four repeats passed all 140 file-backed probes
across 28 checkpoints. The shared runs added 42 installed boots, 35 clean
shutdowns and 118 verified archives to the native results above.

Across both builds, **18 passing rebase runs** exercised 16 EFI updates
and 41 subsequent boots into an older reader (10 Alma 9, 15 Alma 10 and
16 recovery). All 302 final journal archives verified without deferral.
See the [workstation results](workstation-rebase-qualification.md#alma-10-welcome-and-efi-retest)
for the graphical coverage. The failed capture is excluded from all totals.

## KDE integration and hardware filtering

The merged inventory has 60 native rows and 32 shared image names. All eight
KDE recipes finish with the same shutdown initramfs link and signed sibling
repository policy as the other desktops. KDE uses SDDM and Plasma Wayland.
New VM runs use the installed `current rebase` command with an explicit image,
channel and source revision. The earlier VM driver staged deployments itself.
Its results are historical and cannot qualify the new command or KDE.

The VM workflow takes explicit ISO run, ISO source and image source inputs.
Use an exact build receipt and a signed branch channel. Record source, target,
ordinary target reboot and rollback login evidence for every pair. Inspect
Flatpak snapshots separately from session success. Retest graphical login on
real hardware before claiming any GPU qualification.

### UEFI results for setup API 2

Both [native installer artifacts](https://github.com/Pelagians/Current/actions/runs/52036267852)
and all [12 standard x86_64 images](https://github.com/Pelagians/Current/actions/runs/52036266284)
built at `cc3e16b1b7e073d86b13b72a82e10fea2b6509f7`.
The [x86_64 ISO](https://github.com/Pelagians/Current/actions/runs/52036267852/artifacts/17946962986)
has SHA-256 `ec3025fe4c158839b1e5f5e9a7357b662cb428f56ba7d1d3acb6e2cf09acb566`.
The [aarch64 ISO](https://github.com/Pelagians/Current/actions/runs/52036267852/artifacts/17947455704)
has a build receipt only. All guest results here used fresh x86_64 UEFI/KVM
disks with Secure Boot disabled. Native image references in the VM receipts
include the run, attempt and distro version. Store the receipts alongside any
copied artifacts.

- [Bootstrap reboot](https://github.com/Pelagians/Current/actions/runs/52037855032)
  passed the XFS feature, locale, authenticated setup, network, journal and
  shutdown checks. The language screen still shows Anaconda Bluesky test
  branding and missing Japanese and Chinese glyphs.
  [Btrfs refusal](https://github.com/Pelagians/Current/actions/runs/52037855432)
  left the entire disk unallocated and Begin Installation disabled.
- [Alma 9 server](https://github.com/Pelagians/Current/actions/runs/52037855363)
  passed the first boot, ordinary reboot, exact rollback and preserved setup
  receipt. The [prior guest](https://github.com/Pelagians/Current/actions/runs/52027744148)
  lost D-Bus access to the SELinux contexts. The Alma 9 tmpfiles rule restores
  only the policy directory label. Both corrected boots deferred the foreign
  EFI update and retained the Fedora firmware entry.
- In all six runs below the installed `current rebase` staged a signed target.
  Boot, ordinary target reboot, exact source rollback, authenticated recovery,
  retained account/network, enforcing SELinux and closed journals passed.
  The harness checked five shutdown pivots and oldroot unmounts per guest.
  These results do not clear the bootupd maintenance issue below.

| Source server | Target server | UEFI run |
| --- | --- | --- |
| Fedora 45 | Alma 9 | [52037855056](https://github.com/Pelagians/Current/actions/runs/52037855056) |
| Alma 9 | Fedora 45 | [52037855867](https://github.com/Pelagians/Current/actions/runs/52037855867) |
| Fedora 45 | Alma 10 | [52038214987](https://github.com/Pelagians/Current/actions/runs/52038214987) |
| Alma 10 | Fedora 45 | [52038215068](https://github.com/Pelagians/Current/actions/runs/52038215068) |
| Alma 10 | Alma 9 | [52038215398](https://github.com/Pelagians/Current/actions/runs/52038215398) |
| Alma 9 | Alma 10 | [52038215180](https://github.com/Pelagians/Current/actions/runs/52038215180) |

See the [workstation runs](workstation-rebase-qualification.md#setup-api-2-graphical-runs)
for the separate graphical login, onboarding and rollback results.

### Shared branch publication and follow-up runs

[Build 52042202871](https://github.com/Pelagians/Current/actions/runs/52042202871)
at `41c7c10ae3cb1be1e07eda11d75a21dfec961f6f` passed 32 x86_64 and
28 aarch64 builds, including 15 KDE variants. The [publication job](https://github.com/Pelagians/Current/actions/runs/52042202871/job/160932992334)
signed the complete indexes on `br-codex_unified-installer`. A second
registry check matched the 32 indexes, 60 child digests and native build
identities, and 28 ARM aliases against the same run's receipts. Cosign
verified all 32 index signatures against the repository key. The ISO pin and
all 12 booted native VM images below also passed independent signature checks.

Two additional UEFI/KVM runs used the same API 2 ISO with this shared
channel and harness `a243ebff`. All four booted image digests matched the
published x86_64 children at source, target, ordinary target reboot and
rollback. Both runs passed five shutdowns and bootstrap recovery.

| Run | Source digest | Target digest |
| --- | --- | --- |
| [Fedora KDE → Alma 9 KDE](https://github.com/Pelagians/Current/actions/runs/52058159368) | `sha256:ad7cb4cbd2542400b15019d2bf23f9fe05093b65c9f40c46dd15b430306e541d` | `sha256:d06b1c8089d655675c8c095a2c50af10e215701ad6cc5ef479168c0a591740a7` |
| [Alma 10 server → Alma 9 server](https://github.com/Pelagians/Current/actions/runs/52058160561) | `sha256:9d25816751ff936add4338603eb53d297cf2af1ceef6bd38e471cd0f27081ddf` | `sha256:551334c541b6707f8132bcc025f1bbd05d1abb411221be6e06193424806e1b84` |

The shared KDE run adds four real SDDM logins and reproduced the older
bootstrap's bootupd reader failure after Fedora 45. The server run retained
the Fedora firmware entry with no failed updater unit. Other shared digests
still require boot testing. No stable release tag was advanced.

### Verified native VM payloads

Across the 20 passing runs, all 12 standard images booted. The six server
and eleven workstation pairs checked 85 shutdowns. The standalone bootstrap
and Alma 9 rollback tests added four. There were 44 graphical logins. Three
earlier harness failures and a genuine intermittent welcome crash are recorded
in the workstation table's notes. Passing retries do not clear the crash.

The installed bootstrap kept its registry reference pinned to
`sha256:0b1a4b66f12adf391df3dac24d46637f506f1b4afd2f3e6eef18bbd2a2a33aa5`.
Its reserialized ISO manifest had the booted digest
`sha256:69a97e894e6d5a2cea79f15a560476315bf56382490ae7bce4948f1484a02964`.
All signed destinations below were checked against the source revision
and the native digest. The branch publication is a separate build.

| Image | Booted x86_64 digest |
| --- | --- |
| `alma10-cosmic` | `sha256:b2f41ddfc11c3c790448b802b252a634da542ad5b66027afa678e27ffe5334c2` |
| `alma10-gnome` | `sha256:537b9639ac749dfdeb0e9de746fd643d4002baa664420ecca6640f9a137594be` |
| `alma10-kde` | `sha256:31c1b75539aac6e32529d45a7b74db04d157b436ca22cb027f3aa8c6bb952545` |
| `alma10-server` | `sha256:02bc08dca377c2445f96cf570fbbed4088a77ec726d6a19c9aa44ba0550b678a` |
| `alma9-cosmic` | `sha256:63ea9e0eb5ddde72fcb6dc593852cbc799f919317e063358103fdf3f04ba0ae0` |
| `alma9-gnome` | `sha256:77728222a2ed826c04a70b512ef47ada9f2d8084ec8d5e87ed7095802a1e7ee1` |
| `alma9-kde` | `sha256:e815c431c6dbab9966e3d10947c5deec8518c284d48a5b01fb3b8c9352dda891` |
| `alma9-server` | `sha256:326ec10371e360b44e56da202a8f85e7fd3b13d6f2ce27e1d62ed279f69d99d0` |
| `fedora-cosmic` | `sha256:f96a12367cfdb33b7b889654ae50e44057f5b02530924e45ef32fa663699e07e` |
| `fedora-gnome` | `sha256:5eab5f4172e51675635db5a46eb24c723c4fc49bb2981e3143ca48885e26c849` |
| `fedora-kde` | `sha256:7f05f22a256a069cd4764cb446ed1464bc65c82d2bfebe5fa3338f17888e5186` |
| `fedora-server` | `sha256:7a469249e09ade8d5de778d367703e17a996e0912a10ecfba6bae0f828f535b4` |

### Fedora 45 shutdown

[Before the fix](https://github.com/Pelagians/Current/actions/runs/52030345761),
both Fedora KDE exits left the XFS root device busy after the oldroot unmount.
[systemd](https://github.com/systemd/systemd/blob/v262.2/src/shutdown/umount.c#L440-L468)
parked the OSTree `/etc` bind below `/run/shutdown/mounts`.
[dracut](https://github.com/dracut-ng/dracut/blob/111/modules.d/86shutdown/shutdown.sh#L26-L68)
moved that tree to `/oldsys/run` before unmounting oldroot.
A [disposable exitrd probe](https://github.com/Pelagians/Current/actions/runs/52031392903)
confirmed the remaining mount and its XFS device. The temporary probe was removed.
Fedora now ships a shutdown hook before device-mapper teardown. It recognizes
only a read-only XFS bind for the deployment's exact `etc` directory in that
parking area. It requests an ordinary bounded unmount and lets dracut retry
a busy mount. [Packaged hook](https://github.com/Pelagians/Current/actions/runs/52036037464)
and [KDE rerun](https://github.com/Pelagians/Current/actions/runs/52038670146)
both showed the XFS unmount without a final device-mapper failure.

### Reproducing the VM runs

For a full candidate run the existing current-builder workflow. To iterate on
standard x86_64 destinations, dispatch it with `installer_vm_only=true`.
The validation job applies `--driver standard` to the x86_64 matrix, covering
both roles. It uses the normal native signing and digest checks and skips
ARM jobs and shared index publication. Stable pushes, scheduled builds and
normal PR builds use the full inventory. Never use a partial run as publication evidence.

In the VM workflow use `iso_run` and `iso_revision` from the ISO build and
`image_revision` from the native image build. For native branch runs, set the
source and target channels separately. For example, the Fedora 45 and Alma 9
channels on the PR branch are
`br-codex_unified-installer-run-<run>-<attempt>-amd64-45` and
`br-codex_unified-installer-run-<run>-<attempt>-amd64-9`.
Use `workstation-mdns-flow` with explicit source and target distributions and
desktops, or `rebase-locale-flow` for servers. By default both deployments
must match `image_revision`. For a different target commit supply both
`target_channel` and `target_revision` (the full commit ID). Testing a
same-distribution server rebase requires distinct channels, revisions
and native digests. Recheck the digest and source
revision in each uploaded receipt, including after reboot and rollback.

The harness boots the original ISO to graphical Anaconda. A second boot
supplies disposable Kickstart answers. Manual storage entry and a fully
interactive installation still need testing. The greeter logins
use keyboard/pointer input and the installed display manager. Secure Boot is
opt-in for this workflow. Retained COSMIC onboarding state is reported separately from first use.

### Firmware ownership across distribution changes

Discard API 1 test media and destinations. [Direct Alma 9 installation](https://github.com/Pelagians/Current/actions/runs/52033460975)
completed the switch, enforcing login and first-boot acceptance. After a clean
XFS unmount, OVMF reported `EFI/fedora/shimx64.efi: Not Found` on the next
boot and returned to the DVD. Dropping the DVD would only hide that failure.
[bootupd 0.2.35](https://github.com/coreos/bootupd/blob/v0.2.35/src/efi.rs#L514-L567)
diffs managed EFI files against the new payload. Its [removal step](https://github.com/coreos/bootupd/blob/v0.2.35/src/filetree.rs#L433-L455)
can retire another vendor's loaders. Updating the firmware entry is part of
installation, separate from this update path.

The [captured EFI inventory](https://github.com/Pelagians/Current/actions/runs/52035846731)
shows both Fedora executables disappearing when bootupd replaced Fedora
GRUB 2.12 with AlmaLinux GRUB 2.06. The same [Alma 10 → Alma 9 failure](https://github.com/Pelagians/Current/actions/runs/52033469350)
reproduced on the ordinary target reboot.

All API 2 images add a vendor `ExecCondition` to `bootloader-update.service`.
Compare the architecture-specific shim and GRUB pair in the installed
`/boot/bootupd-state.json` inventory with the versioned or legacy image
assets. Other vendors on a shared ESP do not establish ownership. A mismatch
or missing proof defers automatic updates and logs why. No EFI files or
firmware entries are copied or rewritten by the condition. BIOS is unchanged.

**Security maintenance is still required.** Check `sudo bootupctl status`
and `journalctl -b -u bootloader-update.service`. Apply outstanding bootloader
updates promptly from a maintained deployment matching the original vendor.
Do not force a foreign `bootupctl update`. If a previous test image has
already lost the firmware entry's loader, use trusted vendor rescue media
to restore the original signed boot chain before trying a rollback. The
guard prevents new changes and cannot restore missing files.

**Reader compatibility after Fedora 45.** The [Alma 9 → Fedora 45 run](https://github.com/Pelagians/Current/actions/runs/52037855867)
retained the correct EFI owner and booted all deployments. Its
`recovery-bootstrap-diagnostics.log` still shows a failed automatic update
and failed manual status probe. The Fedora 45 [bootupd 0.4.1 module](https://github.com/coreos/bootupd/blob/v0.4.1/src/packagesystem.rs#L14-L20)
accepts the older `rpm_evr` field but writes `evr`.
The Fedora 44 [0.3.2 reader](https://github.com/coreos/bootupd/blob/v0.3.2/src/packagesystem.rs#L14-L18)
requires `rpm_evr`. Older Alma tools can also fail the diagnostic
`bootupctl status` probe despite correct vendor deferral. Do not edit the
state or downgrade the EFI files. Use a compatible Fedora deployment for
maintenance.

The new Fedora 44 bootstrap and Alma 9/10 recipes rebuild the exact native
bootupd source RPM in a separate BlueBuild stage for each architecture.
[The reader backport](../../files/bootupd/evr.patch) accepts `evr` as a Serde
alias. Native serialization still writes `rpm_evr`. Fedora 45 continues to use
its unmodified updater. The backport handles disks already serviced by Fedora
45 without editing state, copying EFI assets or changing update eligibility.
Previously installed recovery deployments retain their original binaries.

[The builder](../../files/bootupd/build.sh) pins the native source RPM and
matching upstream test archive by SHA-256. Cargo uses the packaged vendor
tree offline. The native Rust tests deserialize the
[failed guest's saved state](../../files/bootupd/fedora45-state.json), compare
it against older Fedora metadata, verify legacy output and reject duplicate
or malformed version fields. The upstream RPM parser tests use native package
suffixes on ARM because the parser checks the build architecture. An offline
DNF transaction accepts only the exact installed version and architecture
plus the local release suffix. Review the source pin when the base changes
and retire the backport when native readers pass both state formats.

For each installed boot the VM harness records the active Fedora shim in
BootCurrent and BootOrder, checks both loader files, and requires managed
EFI metadata from `sudo bootupctl status --json`. It checks failed units
before and after this probe because bootupctl resets its transient unit.
Status or unit errors fail the run after collecting rollback diagnostics.
A missing loader or fallback boot stops the run immediately.

### Fedora 44 live boot regression

Quay withdrew the original Fedora 44 index. The replacement 44.20261226.0
base contains bootc 1.17.6. With the updated base, both
[installation](https://github.com/Pelagians/Current/actions/runs/52016640730)
and [negative storage](https://github.com/Pelagians/Current/actions/runs/52016641877)
guests stopped after dracut pre-pivot. Discard the ISOs from run `52015251990`.
In the [diagnostic guest](https://github.com/Pelagians/Current/actions/runs/52019941034)
the initrd manager discarded the `bootc-root-setup.service`,
`initrd-root-fs.target` and `initrd-parse-etc.service` jobs with
`Unit sysroot.mount not found`. The extracted x86_64 ISO initrd contained
the [new required dependency](https://github.com/bootc-dev/bootc/commit/3a4b3d183ac77e6aefe25e2cf370f788e666d228).
Anaconda mounts its live stage through a dracut hook without a deployment
or that mount unit. To reproduce the trace, enable `trace_initrd` for a VM
dispatch. Only the automated boot adds console tracing.

The installer now omits the bootc deployment module from its live initrd
and checks the resulting module list at build time. Anaconda still uses bootc
to install the verified payload. The bootstrap and normal images keep their
deployment modules. Use native Ubuntu 24.04 builders on both architectures.
[The 26.04 x86_64 runner](https://github.com/Pelagians/Current/actions/runs/52013046474)
failed while osbuild mounted the containers-storage source.

## Initial audit and implementation layout — 2026-10-20

Baseline: stable e71fb4b0. The Alma 10 Anaconda installer already separates its
runtime and installed payload, preserves manual storage/users, defaults to XFS,
and restores signed EFI assets from bootupd. Keep its script/workflow unchanged.
The shared TSV is authoritative for 45 native candidates and 24 shared public
image names; reuse its strict parser in both build tooling and setup. Do not
introduce a second inventory or replace ARM compatibility aliases.

`current rebase` provides an architecture-filtered fzf picker, but no hardware
qualification or persistent transaction state. Leave that established interface
alone. Add `current setup` dispatch before just, with a reusable Python package
in `files/setup/usr/lib/current_setup`. Shared destination images include its
boot-state reconciler so staging can be distinguished from successful boot.

`core-base.yml` includes k3s, PCP and Tailscale; `core.yml` adds Cockpit/Ceph and
development tools. Neither is a minimal bootstrap. `recipes/bootstrap.yml` uses
the Fedora bootc base, a small package set, the existing signing module and
repository public key. Fedora is provisional for hardware enablement; Alma's
older kernel and EL10 CPU baseline constrain the initial bootstrap. No distro
transition was boot-qualified at the initial audit; current results are recorded
below. Keep firmware/kernel/shim from the base.

The new `installer/unified` runtime follows the existing Anaconda model using
the unified image-builder CLI and `bootc-generic-iso`. Installer-only credentials,
Anaconda services and packages never enter the bootstrap payload. Use native
runners and architecture-specific EFI assets. Existing installer workflows stay.

First-boot prompting belongs to an authenticated local console login, guarded by
a vendor bootstrap marker. No root autologin or blocking system service reads
from a user's terminal. SSH remains usable; `sudo current setup` resumes. State
lives in `/var/lib/current/setup`, never in a bootstrap-owned default.target.
Destination display-manager reconciliation retains authority.

## Consulted upstream documentation

- [BlueBuild](https://blue-build.org/) and [ISO wrapper](https://blue-build.org/how-to/generate-iso/): the wrapper uses build-container-installer.
- [bootc](https://bootc.dev/) and [switch](https://bootc.dev/bootc/man/bootc-switch.8.html): digest targets, signature-policy enforcement and explicit reboot.
- [image-builder ISOs](https://osbuild.org/docs/developer-guide/projects/image-builder/advanced/bootc/isos/): prefer bootc-generic-iso; bootc-installer is historical; separate runtime and embedded payload.
- [CLI usage](https://osbuild.org/docs/developer-guide/projects/image-builder/usage/): local container storage, buildroot, filesystem and seed options.
- [CLI installation](https://osbuild.org/docs/developer-guide/projects/image-builder/installation/): native x64 and ARM container tooling.

Upstream documents an Anaconda systemd-remount-fs failure. Record it in VM tests;
do not silently mask the unit. Cross-distribution bootloader, SELinux, /etc merge
and retained network/user configuration need explicit tests before qualification.

## Backend and frontend contract

`hardware.py` reads CPU flags (intersection across cores), PCI display devices,
UEFI variables and DMI/device-tree platform strings. `matrix.py` is the same
strict parser used by `scripts/image_matrix.py`; the latter retains build-side
recipe graph traversal and existing public interfaces. `execution.py` owns
subprocesses, registry resolution, effective signature-policy checking, locking,
atomic/fsynced state and boot observation. `cli.py` owns only presentation,
questionnaire orchestration and confirmation. No menu library is required.

`current setup plan` emits schema-1 JSON with hardware, preferences, recommended
candidate, eligible alternatives, rejection reasons and warnings. It is read-only
and does not contact a registry. `--fixture`, `--matrix` and `--compatibility`
overrides are permitted only for plan/dry-run. Real staging always discovers the
host again and reads the installed vendor catalogue. A GUI can call these Python
functions or consume the JSON plan; keep execution behind ordinary administrator
authentication and explicit confirmation. Do not put arbitrary image-reference
entry, shell commands or hardware overrides into a privileged GUI API.

The questionnaire asks distribution, server/workstation and (for workstations)
desktop. Auto currently prefers Fedora, avoiding an initial cross-distribution
switch. Within that distribution it prefers a compatible open NVIDIA lane, then
R580, then standard. Preferences filter candidates before ranking; the inventory
never silently invents a missing distro/driver combination.

The companion JSON is compatibility evidence, not another image inventory:

- x86_64 and aarch64 are accepted; UEFI is required in this first implementation.
- Alma 9 requires x86-64-v2; Current's default Alma 10 lane requires v3. The
  separate Alma x86-64-v2 product is not in Current's inventory. See
  [Alma 10 architecture policy](https://wiki.almalinux.org/release-notes/10.0.html).
- AMD/Intel and recognized virtual graphics use standard images without claiming
  device-level rendering qualification. Headless systems also use standard.
- The schema-2 compatibility catalogue contains 1,146 entries for 459 NVIDIA
  device IDs. Of those entries, 768 require a matching subsystem vendor and
  subsystem device. Match exact subsystem records first. Only explicit generic
  records permit device-only matching. Multiple NVIDIA GPUs require a common
  driver. Prefer open when possible, including hybrid systems. Hide other lanes.
  Hybrid display routing remains untested.
- Unknown GPUs require manual selection. Unknown NVIDIA IDs only offer standard
  fallback, with an explicit warning that graphics/acceleration may not work.
  A missing driver in a specifically requested distribution requires explicit
  manual fallback. Auto selection skips that distribution.
- NVIDIA candidates are withheld when Secure Boot is enabled or unknown because
  signing/enrollment is not driver-qualified. Standard fallback is still marked
  experimental. This does not establish Secure Boot qualification of the base.
- Apple/Asahi platform strings and non-UEFI ARM fail closed. Other ARM UEFI
  candidates still need board/firmware testing; successful native image builds do
  not provide an Apple hardware port.

Regenerate with `python3 scripts/render-setup-gpus.py` on a maintainer host
with `rpm2cpio` and `cpio`. Use `--check` for a reproducibility check or
`--directory PATH` for cached pinned RPMs. The generator verifies SHA-256,
reads only `supported-gpus.json` and requires identical data for both
[NVIDIA x86_64](https://developer.download.nvidia.com/compute/cuda/repos/rhel9/x86_64/)
and [SBSA](https://developer.download.nvidia.com/compute/cuda/repos/rhel9/sbsa/)
packages. It drops legacy branches, requires `kernelopen` in 620.70.10 for
open and uses 580.196.11 for proprietary support. On an open-capable GPU,
580 must also report `gsp_proprietary_supported`. This excludes
[open-only platforms](https://developer.nvidia.com/blog/nvidia-transitions-fully-towards-open-source-gpu-kernel-modules/).
Review each new version against the image packages and NVIDIA release notes.
These snapshots guide filtering, while actual distro packages may differ.
No RPM download or extraction is required at setup time.

The [Fedora ARM build](https://github.com/Pelagians/Current/actions/runs/52042202871/job/160913906717)
installed 620.85.02. The corresponding Fedora 45 aarch64 driver RPM's
`supported-gpus.json` produced the same 843 open-module keys and names as
the pinned 620.70.10 table. The other sampled server builds used the pinned
versions. These are PCI inventory checks only. No NVIDIA hardware was booted.

All recommendations report inventory-only build status and false boot/driver
qualification. Registry resolution verifies a single native child, architecture,
Linux OS, digest, bootc/revision labels and `io.current.setup-api=2`. API 2
requires both the reconciler and the EFI vendor check. Reject older images,
even if their signatures are valid. A candidate needs independent
build, boot and driver evidence before those claims can change. No qualification
flag is inferred from a signed artifact.

## Trust, state and recovery

The bootstrap uses the existing repository `cosign.pub` and BlueBuild signing
module. Its build-time policy extension requires that same key with repository
identity binding for Current destinations. Setup rejects a more specific
permissive override. `bootc switch --enforce-container-sigpolicy --retain` performs
signature verification and staging; errors from either remain recovery errors.
There is no insecure switch option, alternate registry or alternate key input.
ISO construction separately verifies the exact bootstrap digest with cosign.

State schema 1 is stored root-only in `/var/lib/current/setup/state.json` with a
nonblocking flock. Each transition uses a same-directory temporary file, fsync,
rename and directory fsync. A source deployment receipt, selection, hardware,
resolved target/revision, boot ID and phase history remain available on failure.

| State | Meaning / next action |
| --- | --- |
| not-configured | No selection; authenticate and start the questionnaire. |
| image-selected | Review accepted; validation/staging pending or interrupted. |
| image-staged | Exact native digest observed in bootc's staged slot; reboot pending. |
| destination-booted | Exact target reference and digest observed in booted slot. |
| complete | User accepted networking and intended login/session after destination boot. |
| recovery-required | A command failed, target disappeared, or a rollback was observed; inspect and resume. |

The vendor systemd service only observes state; it never downloads, switches or
reboots. It is inert without a receipt. Interrupted staging is reconciled against
bootc status before retry; an existing unrelated staged deployment is never
intentionally replaced. Do not run separate bootc transactions concurrently with
setup: the setup lock serializes setup sessions, not every external bootc client.
State corruption fails closed and is retained for diagnosis. Do not delete state
as the first recovery step.

The console profile hook requires an interactive authenticated local login and
bootstrap vendor marker. Wheel users authenticate through normal sudo; root is
locked by the installer. SSH never auto-starts the questionnaire. No default
password, autologin, sudo exemption or root getty is installed in the payload.
The Anaconda runtime's install/root login arrangement is confined to the ISO.

The bootstrap's default target is vendor-owned under `/usr/lib`, not a persistent
`/etc/systemd/system/default.target` override. A leftover profile file is inert
when the vendor marker disappears. The destination owns its display manager and
default target; no user homes, session preferences or NetworkManager profiles are
rewritten. The shared workstation reconciliation remains unchanged.

Rollback: keep the previous deployment and choose it from the boot menu if the
new destination cannot boot. From a booted destination, `sudo bootc rollback`
stages the previous deployment; reboot explicitly when ready. Capture `bootc
status --json`, `journalctl -b -u current-setup-reconcile.service`, the setup receipt,
and the previous boot's journal before changing anything else. Resume with
`sudo current setup`. Matching a staged or booted digest also requires bootc
to report `containerPolicy`. After completed rollback, only the original
bootstrap marker and exact source reference with no pending deployment
allow a confirmed restart. A local rollback must match the original embedded
manifest digest. A signed switch back to the identical immutable bootstrap
reference can reuse the retained deployment. A fresh pull must match the
native registry digest with `containerPolicy`. ISO embedding can reserialize
layers and thus change the local manifest digest. A new selection retains the previous accepted
target and digest. A newer unrelated staged update requires operator review.
`--retain` preserves the prior image reference; this is not an archival guarantee
across later unrelated upgrades. Snapshot the disposable VM disk for qualification.

Setup stages a digest to prevent tag movement between validation and installation.
It stays pinned: `bootc upgrade` will not track `latest` while pinned. After
qualification, explicitly use the ordinary Current rebase flow to choose a moving
channel. Setup itself does not silently move the digest back to a tag.

## Native ISO builds

The recipe pins Fedora 44's multi-architecture base index. The installer runtime
uses the same pinned base but adds Anaconda, native shim/CD-boot GRUB, fonts,
initramfs and ISO tools. The builder is also pinned by index digest. The wrapper
refuses architecture emulation, unpinned inputs and nonempty output directories;
sets XFS/seed 42; records source commit and runtime image ID; and writes a portable
SHA256 checksum beside `current-installer-x86_64.iso` or
`current-installer-aarch64.iso`.

The native workflow builds and signs isolated bootstrap repositories
`current-bootstrap-x86_64` and `current-bootstrap-aarch64`. Unique run/attempt tags
and revision labels prevent an old or concurrent build from being installed.
These are intermediate payload artifacts, not new user-facing destination lanes.
The eventual distribution remains two ISO names. Existing destination indexes
and ARM migration aliases remain unchanged. ISO artifacts are experimental CI
artifacts, not release assets.

After building/signing a bootstrap, run on a native Linux builder with sudo,
Podman and cosign (both image-builder and its native buildroot are containers):

```bash
# Substitute the verified native bootstrap digest; do not paste the placeholder.
CURRENT_INSTALLER_PAYLOAD_REF='ghcr.io/pelagians/current-bootstrap-x86_64@sha256:<digest>' \
  bash scripts/build-unified-installer-iso.sh

# On an aarch64 builder:
CURRENT_INSTALLER_ARCH=aarch64 \
CURRENT_INSTALLER_PAYLOAD_REF='ghcr.io/pelagians/current-bootstrap-aarch64@sha256:<digest>' \
  bash scripts/build-unified-installer-iso.sh
```

Alternatively run **Build experimental unified installer** on the feature branch.
The workflow prepares the native BlueBuild recipe, checks the built revision,
verifies its signature and supplies its digest automatically. It uses x64 and
native GitHub ARM runners. It does not flash media or install on runner disks.

The script accepts pinned `CURRENT_IMAGE_BUILDER` and `CURRENT_INSTALLER_BASE`
overrides and a new `CURRENT_INSTALLER_OUTPUT_DIR`. Package repositories and
BlueBuild modules still evolve: pinned OCI inputs and a fixed seed improve
repeatability but do not establish byte-for-byte reproducibility. Preserve
build logs, RPM metadata and receipts. For release reproducibility, qualify
snapshot package repositories and pin the module/tool versions as well.

## Qualification gates

The current ISOs use source `480b323e`; [both native builds](https://github.com/Pelagians/Current/actions/runs/39917099704)
passed, with x86_64 checksum `f8e20767...`. The strict fresh
[bootstrap control](https://github.com/Pelagians/Current/actions/runs/39919245213)
passed locale, complete native Avahi journal, account/authentication, reboot and
shutdown checks. Five amended server/GNOME flows at `dc78334d` passed with this
ISO. All 45 native `dc78334d` image jobs passed, but its publisher was cancelled
as superseded; independent checks at that cancellation matched shared references
to the prior complete `809c0fc3` build.

The earlier [destination/publication rebuild](https://github.com/Pelagians/Current/actions/runs/39932122029)
at `782560bf` adds only the measured COSMIC country-data compatibility correction.
All 45 native jobs and three final-source COSMIC functional flows passed,
including fresh Alma 9 welcome completion, 12 real graphical logins, 15 shutdown
pivots and 54 final archives. The complete publisher passed all 51 jobs; independent checks matched 45 native
receipts, 24 shared indexes, 21 ARM references and the three tested COSMIC native
source/target digests.
Those functional runs retained portal shutdown panics, welcome-window clipping
and an Alma 10 rendering artifact. Subsequent native repairs address the portal
unwind, welcome sizing/scrolling, transparent-panel repaint and EL9 OSK parser/
worker failures. All three signed-candidate complete UEFI flows passed; their
twelve session boots contain no COSMIC panics, cores or keymap errors, and the
sampled original frames have visible controls and clean dock margins. Portal
disconnect errors remain visible. Normal image source `243ebb2b` passed all
45 native builds and publication, with all shared/native references independently
matched. All three normal-image flows also passed, with twelve complete session
boots, clean sampled dock margins, ordinary reboot and exact rollback. Their
separate UEFI acceptance and exact harness revisions are in the
[current repair evidence](workstation-rebase-qualification.md#normal-recipe-acceptance-2026-10-23-continuation).
This bounded software-virtio result does not qualify physical GPU behavior,
repaint cost, arbitrary scaling or actual touch input. The installer payload
remains at its separately recorded ISO revision.
Test-only commits reuse the recorded product revision; they do not change the
installed payload.

The preceding `3bdfcaa1` product / `6d27cf9a` installer baseline passed both ISOs,
all 51 native/publication jobs, 45 native receipts, 24 shared indexes and 21 ARM
compatibility references, plus fourteen complete workstation flows. The
[earlier workstation matrix](workstation-rebase-qualification.md#current-complete-flow-matrix)
is historical evidence for those exact receipts, not a pass for the amended payload/destination revision.

The installer exposes only the missing SELinux API submount to Anaconda's
installed-root account setup and retains its reverse-order teardown. New homes
and account files receive native-policy labels without forcing SELinux user/range
values. Existing home trees are excluded from the added relabel hook. The fresh
[bootstrap control](https://github.com/Pelagians/Current/actions/runs/39894407267)
passed native label assertions, authenticated setup and reboot with enforcing
SELinux and a clean shutdown. Workstation builds provision Avahi through
package-derived sysusers records; an EL9-only Brew drop-in uses the supported
no-overwrite copy option. Native workstation health checks are mandatory in the
current matrix, alongside real password login, reboot and exact-source rollback.

The preceding `e8fc3698` product / `7eae0d4b` ISO baseline passed all six directed
server distro pairs and all six same-distro GNOME↔COSMIC directions. Those are
historical results, not newly repeated server/same-distro tests of `3bdfcaa1`.
Shutdown and closed-journal gates remain mandatory in current workstation flows;
Alma 9's unsupported Fedora archives must pass the final bootstrap reader.

| Transition / hardware | Status |
| --- | --- |
| Fresh x86_64 bootstrap | Current ISO passed native labels, English locale, Avahi startup, authenticated setup resume and reboot |
| Fedora / Alma 10 / Alma 9 cross-distro GNOME and COSMIC | Three strict GNOME flows passed at dc78334d; all three repaired COSMIC candidate flows passed at 09f7af10, with bounded rendering and complete-boot panic checks; all three normal 243ebb2b flows also passed with original-frame and complete-journal review |
| Server and same-distro desktop switches | Two complete strict server rebases passed at dc78334d with the Fedora NSS correction; same-distro desktop switches not repeated |
| Generic ARM64 UEFI | See [ARM64 VM results](#secure-boot-and-arm64-uefi). Physical board testing required |
| NVIDIA R580/open, hybrid systems | Synthetic recommendations/build gates only; physical rendering/module tests required |
| Apple Silicon/Asahi | Unsupported and rejected |

The historical runs in this table used root-only XFS and standard drivers with
Secure Boot disabled. See the [separate enrolled runs](#secure-boot-and-arm64-uefi). Reused homes, encrypted/separate-home layouts, custom IDs,
application/Brew-package ABI behavior and physical hardware remain unqualified.
Those historical runs used disposable CI disks. All subsequent local KVM
tests also use disposable virtual disks. No host installation or host bootc
mutation occurred.

Use disposable UEFI VMs with a new virtual disk and snapshot. Never attach the
development host's block devices. For each distro, install the ISO interactively,
confirm XFS, networking, timezone and an administrator, then reboot and record
the authenticated setup launch. Use `--channel br-codex_unified-installer` for matching candidate
destination images after all native builds and the existing index publisher pass.
Older `latest` images without the reconciler intentionally fail validation.

Record ISO checksum, bootstrap/destination digest, source commit, EFI/bootloader
versions, bootc JSON, network profile and UID/home sentinel hashes. Test server
first, then all three desktops with [workstation rebase qualification](workstation-rebase-qualification.md).
Check `systemd-remount-fs.service` explicitly against the upstream warning. Test
registry outage, rejected signature, interrupted staging, reboot, boot-menu
rollback, retained networking/credentials, setup resume and accepted completion.
Repeat with Secure Boot and representative GPU hardware separately. A container
lint pass or ISO build is not a successful installed boot.

Local regression commands (no real bootc mutation):

```bash
python3 -m unittest discover -s scripts/tests -p 'test_runtime_setup.py' -v
python3 -m unittest discover -s scripts/tests -p 'test_image_unified_installer.py' -v
bash scripts/validate-runtime-artifacts.sh
bash scripts/validate-image-matrix.sh
```

The systemd graph checks need ordinary local socket access; a sandbox denial is
an environment failure and must not be hidden by skipping the assertion.

## Qualification history

The following entries preserve results at their recorded revisions, including
superseded failures and artifacts. Use the qualification table above and the
latest receipts below for the current state.

### Initial native build evidence

[CI run 39517286831](https://github.com/Pelagians/Current/actions/runs/39517286831)
built both native bootstraps and passed the isolated runtime/image validators.
Bootstrap lint passed 11 checks with warnings for runtime-directory, log and
`/var` tmpfiles content; these are not boot qualification. Both native installer
runtimes also built with native EFI assets and its Anaconda initramfs.

The first assembly attempt reproduced an upstream containers-storage constraint:
`Copying this image would require changing layer representation ... Destination
specifies a digest`. Skopeo cannot reserialize a local destination named by the
remote compressed-manifest digest. The wrapper now verifies/pulls the immutable
signed remote artifact first, creates a digest-derived local storage tag, and
checks that both names resolve to the identical image ID. Only that local name
is passed for embedding and the Kickstart source. The installed target remains
the original immutable registry reference. No mutable remote tag is trusted and
no signature verification is bypassed. The local transport reference and original
registry target are recorded separately in the build receipt. [Native run 39518324445](https://github.com/Pelagians/Current/actions/runs/39518324445)
validated this transport change on both architectures at source candidate
`c4ad00b92db854ac0981682afe0f687efcde050d`. Both complete bootstrap → Anaconda
runtime → generic ISO builds succeeded, with checksum and provenance receipts:

- [x86_64 artifact](https://github.com/Pelagians/Current/actions/runs/39518324445/artifacts/12309972577): `current-installer-x86_64.iso` (artifact archive approximately 2.15 GB).
- [aarch64 artifact](https://github.com/Pelagians/Current/actions/runs/39518324445/artifacts/12310117567): `current-installer-aarch64.iso` (artifact archive approximately 1.98 GB).

Artifacts expire after seven days; rebuild from the recorded inputs when needed.
These sizes/digests describe CI archives, not installation or boot qualification.
Osbuild also emitted nonfatal read-only `/usr/local/sbin` tmpfiles warnings;
retain the logs and inspect the installed system during boot qualification.
The final follow-up adds exact-digest/wildcard trust-policy precedence and malformed
metadata guards; its isolated setup tests pass, but the linked ISO artifacts
predate that follow-up. Final-HEAD native rebuild results must be checked separately.

Local validation passed all 77 runtime and 65 image tests, including 33 new setup
and installer cases, plus Actionlint 1.7.12, YAML/shell checks and `git diff --check`.
No UEFI VM installation or destination boot is included in these results.

### Disposable UEFI qualification harness

`test-unified-installer-vm.yml` downloads an explicitly selected ISO run, checks
its checksum and exact source receipt, and runs
`scripts/test-unified-installer-vm.py` on the corresponding native runner.
It creates a new 64 GiB sparse disk and a private OVMF or AAVMF variable
store. Existing output paths are refused. No host block devices, forwarded
host ports, shared folders or privileged guest agents are attached.
The workflow records KVM availability and uses bounded software emulation
where nested virtualization is unavailable. See the [firmware profiles](#reproducing-the-firmware-profiles)
for the enrolled and unenrolled controls.

The original ISO boots first with its default arguments for graphical screenshot
review. A second boot uses the original ISO's UEFI GRUB, kernel, initrd and payload,
with a test-only Kickstart supplied through QEMU's user-network gateway. It answers
storage/timezone/user questions and appends a serial console. That automated
storage path is distinct from manually exercising Anaconda's storage/user UI.
The locked root account and normal wheel-user password/sudo authentication remain
in force. Test credentials are generated per VM, redacted from evidence and never
added to an image. Only the newly created `vda` disk is eligible for partitioning.

The harness attempts authenticated first-boot prompting and safe exit, manual
resume on the chosen PR channel, real signature-enforced destination staging,
reboot, retained UID/home sentinel/NetworkManager profile hashes, destination
completion, already-completed resume and bootc rollback. No registry response,
bootc command or hardware discovery is mocked inside the VM. A failed stage keeps
its recovery receipt and fails the test. Run the workstation scenarios
separately for desktop login. Inspect the frames and logs before recording
graphical results. Manual storage interaction, GPU drivers, real power loss
and physical firmware remain separate checks.

Artifacts contain a JSON result, source/digest receipt, QEMU/serial/Anaconda logs
and screenshots. Disk images, EFI variables and Kickstart credentials remain
private ephemeral runner files. Use separate runs for `fedora`, `alma10` and
`alma9`; the workflow accepts the ISO run/revision and destination channel. Record
both ISO and destination source identities: a moving PR channel may be newer
than the installed bootstrap. Keep this workflow experimental until actual
results are recorded below.

### Final implementation build verification — 2026-10-20 (Vancouver)

[Push run 39519851052](https://github.com/Pelagians/Current/actions/runs/39519851052)
succeeded on both native architectures. Both archived `build-inputs.txt` receipts
identify exact branch source `d00468df19b3dca60d51d4ba1a65b0a54602dd60`, including
the final policy-precedence and malformed-metadata guards. This closes the prior
native rebuild gap. Later harness-only changes do not change the installed payload.

| Architecture | ISO SHA256 from archived receipt | Bootstrap digest |
| --- | --- | --- |
| x86_64 | `546538e79b6d235ebfe66efcca98f736fc360dd93d86a1cb2aa7578bed1e00a8` | `sha256:74ea3d799b760dd465edb65743ec8f7ff2b9eab65548b059ebb5d457f88cf2cc` |
| aarch64 | `a02641771479945664eabe77c5dd6557bb5042af0319b1535c9953aeb400d5f9` | `sha256:d24a7f92986b2b009d0c7ac0391c21f4dcb2355e8e3d62a80b6cfa042bb9263a` |

Artifacts: [x86_64](https://github.com/Pelagians/Current/actions/runs/39519851052/artifacts/12310459257),
[aarch64](https://github.com/Pelagians/Current/actions/runs/39519851052/artifacts/12310608726).
The small source/checksum receipts were read independently; the VM harness also
hashes the complete downloaded ISO before boot. These are ISO checksum values,
not GitHub ZIP archive digests. PR-event builds use synthetic merge revisions;
do not silently equate their receipt revision with the branch head.

Harness safety/receipt tests increase local validation to 144 passing tests
(77 runtime, 67 image), with Actionlint and diff checks passing. The runtime suite
requires the bundled Node binary on PATH and ordinary systemd socket access.
The harness follows the upstream [Kickstart bootc contract](https://pykickstart.readthedocs.io/en/latest/kickstart-docs.html#bootc)
and [QEMU monitor interface](https://www.qemu.org/docs/master/system/monitor.html).

[UEFI run 39521364548](https://github.com/Pelagians/Current/actions/runs/39521364548)
verified the full x86_64 ISO checksum, used working KVM on a 15 GiB runner, and
booted the unmodified ISO into graphical Anaconda. The 135/180-second screenshots
were visually inspected: the language-selection welcome screen is rendered.
This qualifies initial UEFI/graphical installer startup only, not installation.
The first continuation failed in the harness before installation: `fdspawn`
closed a serial descriptor still owned by a Python socket, whose later destructor
closed the next QMP descriptor. Ownership is now explicitly transferred with
`detach()`, and QMP/serial handles are closed before restarting. Three real local
QEMU socket lifecycles passed after the fix using an empty 64 MiB emulated machine,
with no disks or guest OS attached. This socket regression check is not boot
qualification. The same original ISO must now continue through installation.

[Diagnostic run 39522612550](https://github.com/Pelagians/Current/actions/runs/39522612550)
repeated the graphical smoke boot but was stopped to inspect a stalled continuation.
Its serial transcript shows keyboard setup text interleaved with serial `linux`
commands: the ISO's GRUB already provided serial input, and the harness consumed a
stale prompt. GRUB rejected the corrupted commands and never started the kernel.
This is a harness failure, not an Anaconda installation result. The continuation
now waits for the rendered menu, uses one serial command stream, checks every
GRUB command for errors, and requires an observed kernel-start message. Anaconda
errors also upload an explicit marker so the harness can stop promptly. The
cancelled run's JSON still says `running` because runner termination interrupted
receipt finalization; the Actions cancellation status is authoritative.

[Installation run 39525121044](https://github.com/Pelagians/Current/actions/runs/39525121044)
booted graphical Anaconda, deployed the checksum-bound bootstrap through its real
bootc payload task, installed the Fedora shim/GRUB EFI entry, and rebooted to the
new administrator's password-authenticated console login. Normal sudo authentication
automatically launched the distribution questionnaire; `q` paused it successfully.
`systemd-remount-fs.service` succeeded, and NetworkManager acquired a DHCP lease.
These are real installed-bootstrap observations, not a destination qualification.

The run used Anaconda `44.30-2.fc44` and exposed a material storage defect: automatic LVM partitioning created a
separate `/home` volume, but the account's home was absent on first boot. Anaconda's
`packaging.log` shows it unmounting and removing `/mnt/sysimage/home` before bootc
deployment, then binding only `/proc`, `/sys`, `/var` and `/boot`. The first boot
mounted `var-home.mount`, hiding the account directory created on the root volume.
This is consistent with the older Anaconda mount assembly path. Upstream
[commit dc4d94d](https://github.com/rhinstaller/anaconda/commit/dc4d94d279fee544b9ab58cef57a3987172963a2)
now preserves user mount points and handles them in `PrepareBootcMountTargetsTask`;
that source is not evidence that the RPM in this ISO contains the fix. Do not
qualify separate-home installation or silently recreate a home after boot.

The next bounded test uses the documented
[`autopart --nohome`](https://pykickstart.readthedocs.io/en/latest/kickstart-docs.html#autopart)
layout, and asserts that the installed home exists and is writable. This test-only
choice does not fix or qualify the shipping automatic partitioning defaults.
The harness also now waits for bash after sudo exits, disables terminal echo and
distinguishes prompt output from echoed commands. The previous run timed out in
that synchronization before any destination staging attempt.

The installed kernel command line also retained `selinux=0` from the generic ISO
runtime. SELinux-enforcing installation and transitions are therefore unqualified;
capture `/proc/cmdline` and `getenforce` in subsequent tests. Resolve runtime versus
payload kernel-argument handling before promoting this ISO. Secure Boot remains
disabled in these disposable VM tests.

[Root-only diagnostic run 39528084333](https://github.com/Pelagians/Current/actions/runs/39528084333)
repeated installation and authenticated setup launch with `autopart --nohome`.
The login shell now entered `/home/currenttest`; the missing-home warning was
absent. A systemd OSC terminal marker immediately before the new shell prompt
exposed another harness parsing assumption. Prompt matching now tolerates those
markers and passed a real local Bash/PTY regression check. Writable-home and
full-flow assertions still require the next VM run.

[Run 39529174507](https://github.com/Pelagians/Current/actions/runs/39529174507)
adds explicit `selinux --enforcing` to test-only Kickstart answers and requires
`getenforce` to report `Enforcing` after installed login. Anaconda 44.30's
[security module](https://github.com/rhinstaller/anaconda/blob/anaconda-44.30/pyanaconda/modules/security/security.py)
honors this installed-system setting; runtime SELinux mode alone is not the
intended installed policy. This is a test, not yet a qualification result.

### Registry publication and enforcing-mode gate

[Destination run 39521369181](https://github.com/Pelagians/Current/actions/runs/39521369181)
passed all 45 native builds and the existing all-record/signature/index publisher.
Its `pr-29` indexes identify synthetic merge source
`52cd589cbde99f2c9bae7f010235eec98c3b84e5`. The real read-only setup resolver
successfully validated these x86_64 children against the live registry:

| Destination | Native digest |
| --- | --- |
| Fedora server | `sha256:776f85a171f439dcb7b2e17e2155bff382917d38b6f96116eaf8d56a58aceb93` |
| Alma 10 server | `sha256:a8096a6c9771a5738ec4d21861881c893c0296b24c65f91ea0dbb4ea7d7c8b7f` |
| Alma 9 server | `sha256:6a0b95ef642ae1505fe2353caabf28ad4ccb52122878368c474bbdd9d13a0cc3` |

Registry metadata and publisher signature verification do not prove a booted
transition. The ISO still names its own exact bootstrap digest and branch source.

[Run 39529174507](https://github.com/Pelagians/Current/actions/runs/39529174507)
passed authenticated first-boot launch, safe exit, shell synchronization and the
writable-home assertion with root-only storage. Installed `/sysroot` was XFS and
`systemd-remount-fs.service` reported `Result=success`. It failed the new security
gate: despite `selinux --enforcing`, Anaconda passed `--karg=selinux=0` to bootc,
and installed `getenforce` returned `Disabled`. The
[Alma 10 attempt](https://github.com/Pelagians/Current/actions/runs/39529627410)
reproduced that bootstrap failure **before any destination selection or staging**.
These runs do not qualify either transition.

The next diagnostic [run 39530314066](https://github.com/Pelagians/Current/actions/runs/39530314066)
uses `selinux=1 enforcing=0` only for the installer runtime and retains the explicit
enforcing payload policy/assertion. Upstream's
[bootc integration source](https://github.com/rhinstaller/anaconda/blob/anaconda-44.30/pyanaconda/modules/payloads/payload/rpm_ostree/installation.py)
describes an enabled-but-permissive installer mode. This bounded test must pass
before changing the shipped ISO arguments; do not remove the enforcing assertion
or call the disabled installation qualified.

### Corrected installer policy and rebuild

[SELinux-enabled runtime run 39530314066](https://github.com/Pelagians/Current/actions/runs/39530314066)
passed authenticated bootstrap login/automatic setup, writable home, XFS `/sysroot`,
NetworkManager connectivity and `getenforce=Enforcing`. The installed kernel used
`selinux=1` without runtime `enforcing=0`. Hardware discovery identified x86-64-v3,
UEFI and virtio graphics, and selection reached the Fedora server review screen.
The network-disconnection test then hit a harness-only QMP keyword collision;
renaming its command argument fixes that, with a regression covering link down/up.
No staging happened in this run.

The installer source now uses the tested SELinux settings and a root-only automatic
layout. XFS remains the default; manual storage remains interactive. Separate-home
layouts still require the upstream Anaconda mount-preservation fix and qualification.
The default root grows without a fixed cap, with a 10 GiB minimum.

Btrfs is explicitly excluded for Alma destination compatibility, not merely avoided
by the default. Anaconda's native root-device allowlist excludes Btrfs. Because
Anaconda 44 has no filesystem denylist, `storage-policy.py` registers one check in
its existing storage validator: Btrfs assigned to a mount point or newly created
by the installer is an error; existing unused Btrfs volumes are left alone. The
build fails if the registration anchor changes and validates the registration anchor and compiles
the actual installed Anaconda source. It preserves every upstream check. Unit
tests cover root/home/data mounts, new formats, unused volumes and source drift.
The VM `reject-btrfs` scenario requests Btrfs and requires the policy error plus
no allocated virtual-disk data (`qemu-img map`) before calling it passed.

These source changes require new native ISO receipts and boot validation. Previous
ISO artifacts remain evidence for their recorded revision only. The bootstrap and
destination backend code are unchanged; no publishing or trust gate was relaxed.

The first policy rebuild, [39531502843](https://github.com/Pelagians/Current/actions/runs/39531502843),
failed on ARM because importing Anaconda's storage package probes live EFI
firmware, absent in the native build container. The build now locates the installed
package without importing its storage module, applies guarded source registration
and compiles it without execution. This does not pretend the build host is UEFI.
Runtime registration and pre-write rejection remain VM qualification gates.
Both repository validators passed after the policy changes: 77 runtime and 70
image tests (147 total); Actionlint and diff checks also passed.

### Fedora server end-to-end result

[Run 39531508575](https://github.com/Pelagians/Current/actions/runs/39531508575)
passed the full server sequence with original ISO source `d00468df`, harness
`d352feee`, test-only root-only storage and SELinux-enabled runtime arguments.
The original default ISO graphical boot was also retained as a separate smoke
check. The installed bootstrap had a writable home, XFS and enforcing SELinux.

Disconnecting the virtual NIC caused a real registry/DNS error. The wizard kept
the selection and offered retry; restoring the link staged native Fedora server
digest `776f85a171f439dcb7b2e17e2155bff382917d38b6f96116eaf8d56a58aceb93`.
Bootc's receipt recorded `signature: containerPolicy` and `phase: image-staged`,
then the same digest booted and the reconciler recorded `destination-booted`.
The original UID, home sentinel and NetworkManager profile hashes survived;
NetworkManager ran and the registry was reachable. Explicit acceptance produced
`complete`, and repeated setup did not restart the questionnaire.

A real `bootc rollback` and reboot returned to the bootstrap with authenticated
login intact. The completed receipt remains historical after rollback; the
bootstrap prints the completed message and directs later changes to `current
rebase`. Do not interpret that receipt as asserting that the destination is still
booted. Destination SELinux enforcement was not separately asserted in this run;
subsequent harness revisions add that check. No graphical desktop or Secure Boot
qualification is implied. Replacement ISO defaults and Btrfs rejection still need
their own VM results.

### Alma 10 staging versus activation

[Run 39531595719](https://github.com/Pelagians/Current/actions/runs/39531595719)
installed the enforcing XFS bootstrap, retained selection through the deliberate
network failure and staged signed Alma 10 native digest
`a8096a6c9771a5738ec4d21861881c893c0296b24c65f91ea0dbb4ea7d7c8b7f`.
The reboot displayed only the original Fedora bootstrap entry and returned to
that bootstrap. `ostree-boot-complete.service` failed; no Alma kernel was observed.
This is an activation failure, not evidence of an Alma XFS kernel failure.
The original test timed out at the unexpected bootstrap wizard; the harness now
recognizes that recovery login and collects bootc/setup state, boot entries and
staged-finalization journals before failing explicitly. Alma 10 remains unqualified.

The next VM revision uses bare `autopart`, so the shipping Anaconda configuration
must supply both the XFS filesystem and root-only layout. It also asserts enforcing
SELinux after the destination reboot, not only on the bootstrap.

### Alma 9 XFS incompatibility — confirmed boot failure

[Run 39531601375](https://github.com/Pelagians/Current/actions/runs/39531601375)
staged signed Alma 9 native digest
`6a0b95ef642ae1505fe2353caabf28ad4ccb52122878368c474bbdd9d13a0cc3`.
GRUB exposed both Alma 9 and the Fedora rollback entry. Alma kernel
`5.14.0-687.58.1.el9_8.x86_64` then rejected `/sysroot`: unknown incompatible
XFS feature `0x80`, error `-22`, and entered the initramfs emergency shell.
The installation log records `parent=1`. Upstream's
[XFS format definitions](https://github.com/torvalds/linux/blob/master/fs/xfs/libxfs/xfs_format.h)
identify bit 7 as parent pointers. This is a real filesystem compatibility failure,
not a signature or image-build failure. Do not use this installer for Alma 9 yet.

The safest next experiment is an explicitly pinned XFS feature profile for every
new XFS installation filesystem, including `/boot`, verified against the oldest
supported destination kernel. The upstream
[mkfs.xfs interface](https://kernel.googlesource.com/pub/scm/fs/xfs/xfsprogs-dev/+/master/man/man8/mkfs.xfs.8.in)
provides `-n parent=0`; disabling that observed blocker alone is not proof of full
compatibility. Validate all enabled features, actual Alma boot, SELinux, network,
rollback and repair tooling before adopting a shipping profile. Do not rewrite
existing filesystem superblocks or switch to Btrfs. Current artifacts retain
Fedora's XFS feature defaults and therefore retain this Alma 9 blocker.

### Corrected native ISO receipts

Both native jobs in [run 39532339329](https://github.com/Pelagians/Current/actions/runs/39532339329)
passed at source `dbdb3cab56b612752fd339af1711848ed53659d9`. This is the shipping
installer/bootstrap revision; subsequent commits change tests and documentation
only. Both archived receipts were independently read and checked, including the
native bootstrap digest and digest-derived embedded source binding.

| Architecture | ISO SHA256 | Artifact |
| --- | --- | --- |
| x86_64 | `3b6b2cf4240cb0bd5061b64ce7e566fc06ec0708a854abdaeaed621fce49a44f` | [12317320241](https://github.com/Pelagians/Current/actions/runs/39532339329/artifacts/12317320241) |
| aarch64 | `08cbb734f7775f673a38ac5316273ed2f5180e56485f941843496ce71744895d` | [12315654996](https://github.com/Pelagians/Current/actions/runs/39532339329/artifacts/12315654996) |

The x86 bootstrap digest is
`65fc1717ea57d8d7b9f5c611d1eead4932edb07ab96ca9129d28a02070308bb8`;
the ARM bootstrap digest is
`7e73aaffa73ec077467a70bdfd5ee6b32a8c2ba11041b0c47df8142879f00747`.
Both receipts pin builder
`b35d715cd67099355b9e2ee022e1f73333b917d5a1a594f01b6a82c366dc10d1`
and Fedora base
`e6fffeed9e9a13ca4d351c1ce4ae2b4a5119fe121268479e247a63a3ba2bfda2`.
ISO SHA256 values differ from GitHub ZIP archive digests. Artifacts expire after
seven days. Native ARM assembly success does not qualify ARM installation.

Replacement-ISO VM runs use harness source `e070faba`, bare `autopart` to exercise
shipping defaults and explicit destination SELinux assertions:
[Fedora](https://github.com/Pelagians/Current/actions/runs/39534009481),
[Btrfs rejection](https://github.com/Pelagians/Current/actions/runs/39534012141), and
[Alma 10 diagnosis](https://github.com/Pelagians/Current/actions/runs/39534014947).
Completed results are recorded below.

The first replacement Btrfs test stopped before installation: Tesseract exceeded
its 15-second deadline while reading an OVMF frame. It did not exercise storage
validation. The harness now limits OCR to one thread and retries a timed-out
frame within the existing overall GRUB deadline; it does not skip that boot gate.

### Corrected ISO Fedora server flow — passed

[Run 39534009481](https://github.com/Pelagians/Current/actions/runs/39534009481)
passed on the replacement x86_64 ISO identified above. The 180-second original
ISO screenshot was visually inspected: graphical Anaconda reached its language
selection screen. The subsequent install supplied automated disk/account answers
with bare `autopart`; the shipped configuration produced a root-only XFS layout,
a writable user home and enforcing SELinux. No `--nohome` or filesystem override
was supplied by the test.

The authenticated console login automatically opened setup, which paused and
resumed correctly. A disconnected NIC caused a real registry failure; retry kept
the questionnaire selection. Bootc staged signed Fedora server native digest
`776f85a171f439dcb7b2e17e2155bff382917d38b6f96116eaf8d56a58aceb93`
and the reboot ran that exact digest. Destination SELinux was **Enforcing**;
UID, home sentinel and NetworkManager profile hashes were retained, networking
was active and the registry reachable. The reconciler moved from `image-staged`
to `destination-booted`; explicit acceptance produced `complete`, and completed
resume did not repeat setup. Real `bootc rollback` and reboot restored authenticated
bootstrap access. The receipt remains historical after that completed rollback.

This qualifies the recorded virtual server sequence, not manual storage/user UI,
GNOME/COSMIC, physical GPUs, Secure Boot, ARM boot or the Alma transitions. The
compatibility catalogue remains conservative; a single virtio VM is not general
hardware qualification.

### Corrected ISO Alma 10 activation — SELinux finalization blocked

[Run 39534014947](https://github.com/Pelagians/Current/actions/runs/39534014947)
reproduced the activation failure on the corrected ISO with shipping defaults.
The enforcing bootstrap installed and staged the same signed Alma 10 digest.
After reboot it returned to the bootstrap, retained authenticated access and
recorded `recovery-required`; the previous selection remained available to resume.
The failure receipt in `ostree-boot-complete.service` reports:

```text
ostree-finalize-staged.service failed on previous boot:
Finalizing deployment: Finalizing SELinux policy:
failed to run semodule: Child process exited with code 1
```

Only the bootstrap boot entry remained; no Alma kernel ran. The previous boot's
journal was not persistent, so the underlying `semodule` stderr is unavailable.
The next diagnostic should enable persistent journaling only in the disposable
VM before staging, then capture the finalizer's complete error and compare the
Fedora/Alma SELinux policy stores and tool versions. Resolve that incompatibility
with a supported policy migration or reconsider the bootstrap base; do not
remove policy stores, disable SELinux or call a staged image boot-qualified.
This result does verify the recovery receipt and authenticated bootstrap path.

The next negative run, [39534995634](https://github.com/Pelagians/Current/actions/runs/39534995634),
reached graphical Anaconda but waited at its summary with Installation Destination
in error and Begin Installation disabled. It was interrupted to inspect that
screen. Correctable GUI validation errors do not execute Kickstart `%onerror`.
The test-only negative Kickstart now starts a read-only log observer in `%pre`:
it forwards the real storage validator's anchored error record and logs to the
runner. It neither calls the validator nor changes storage. The harness still
requires that exact backend error, no post-install marker and an entirely
unwritten virtual disk; it archives `disk-map.json` for review. The observer is
covered by an isolated shell test with mocked HTTP uploads. No shipping ISO or
payload changes were needed.

### Corrected ISO Btrfs rejection — passed

[Run 39536166058](https://github.com/Pelagians/Current/actions/runs/39536166058),
harness `001b6a0c`, passed against the same corrected x86_64 ISO. Anaconda's real
storage validator reported Current's explicit Btrfs error for the planned volume,
root mount and partition, then reported validation failure. The inspected GUI
screenshot shows Installation Destination in error and Begin Installation disabled.
No post-install marker was produced. After stopping the VM, `qemu-img map` reported
one extent covering all 68,719,476,736 bytes, with `present=false`, `zero=true` and
`data=false`: the entire installation disk remained unallocated. This is disk
allocation evidence, not a separate block-I/O trace. The archive includes the
validation logs, screenshot, result receipt and `disk-map.json`.

Final checks after the observer change passed: 77 runtime tests (runtime sources
unchanged), 71 image tests, Actionlint for both new workflows and diff checks.
The shipping installer/bootstrap inputs remain identical to build `dbdb3cab`.
PR #29 stays draft because Alma transitions and the remaining hardware/UI gates
are not qualified. No development-host installation or bootc switch occurred.

### Alma transition fixes under qualification

The Alma 9 kernel rejected XFS incompatible feature bit `0x80`, parent pointers.
The installer now adds `-nparent=0` at Blivet's XFS formatter, for all newly
formatted XFS filesystems (including `/boot` and manual partitioning). XFS remains
the default and the Btrfs validator remains active. Existing filesystems are not
rewritten. An explicit conflicting parent-pointer option is rejected by mkfs.xfs
before formatting. The guarded integration fails the ISO build if Blivet's XFS
task changes; it does not import storage detection during container construction.

A disposable 512 MiB regular-file check with xfsprogs 7.1.1 created XFS with
`parent=0` and incompatible flags `0x6b`; conflicting parent options exited 1.
This verifies the formatter option, not Alma boot compatibility. The replacement
native ISOs and complete Fedora/Alma UEFI flows must still pass before removing
the current transition holds.

The persistent-journal [Alma 10 diagnostic run 39537058913](https://github.com/Pelagians/Current/actions/runs/39537058913)
identified the finalization failure precisely:

```text
bwrap: execvp semodule: No such file or directory
Finalizing deployment: Finalizing SELinux policy: failed to run semodule
```

[OSTree's finalizer](https://github.com/ostreedev/ostree/blob/main/src/libostree/ostree-sysroot-deploy.c)
inherits its service environment while executing the destination's `semodule`.
Fedora's merged bin/sbin layout does not ensure that PATH finds Alma's separate
`/usr/sbin`. A bootstrap-only vendor drop-in now sets the finalizer's PATH to
`/usr/sbin:/usr/bin:/sbin:/bin`. No policy store is deleted and no SELinux checks,
enforcement or policy refresh are disabled. Keeping the setting in bootstrap
`/usr` avoids carrying it into the destination's `/etc`; the VM harness checks
that it disappears after the destination boots, and records the actual previous
finalization journal and XFS feature reports. Full boot qualification is pending.

### Combined Alma fixes: native ISO receipts

Both jobs in [run 39538575885](https://github.com/Pelagians/Current/actions/runs/39538575885)
passed at installer/bootstrap source `7d1994f37f312a1091137b485e988e139187c481`.
Both archived checksum/build-input files were independently read, including the
native architecture, immutable payload and digest-bound embedded source.
Subsequent harness/documentation changes do not change these product inputs.

| Architecture | ISO SHA256 | Artifact |
| --- | --- | --- |
| x86_64 | `e938802184bb8c611d0632447942217470a64701c2e0916a261de011389676fe` | [12318762090](https://github.com/Pelagians/Current/actions/runs/39538575885/artifacts/12318762090) |
| aarch64 | `e3b37d2ca50dbe5ad156b3e5fada1c61acc5e8bccc3765660133a79aa4e2b22f` | [12319315828](https://github.com/Pelagians/Current/actions/runs/39538575885/artifacts/12319315828) |

Signed native bootstrap payloads:

- x86_64: `ghcr.io/pelagians/current-bootstrap-x86_64@sha256:4add8053fcb609c4153e85d76e3f696510476edb673759092ed3c8fe7a99ffca`
- aarch64: `ghcr.io/pelagians/current-bootstrap-aarch64@sha256:982b5578d626450b63cc05173070520c77dc8cd6010675b5504c20f147d8674c`

The pinned Fedora base and image-builder digests are unchanged. These are ISO
hashes, not GitHub ZIP hashes. Artifacts expire after seven days. The ARM result
establishes native assembly only, not UEFI/board/Secure Boot qualification.
The earlier XFS-only build `39537608289` was superseded and cancelled by this
combined build; it is not a qualified artifact.

The final source passed 77 runtime tests and 72 image tests (149 total), Actionlint
for both installer workflows, and diff checks. The three Alma 9 R580 static recipe
contracts also passed. The optional live NVIDIA package-transaction preflight
could not start locally because the sandbox's `/run/user/1000/libpod` is read-only;
that transaction and physical driver qualification were not rerun in this pass.
No driver recipe or destination publishing/trust gate changed.

The same combined-fix ISO passed the [Btrfs rejection run 39539805272](https://github.com/Pelagians/Current/actions/runs/39539805272).
Both the original ISO graphical Anaconda welcome screen and the negative-test
summary screenshot were visually inspected. The validator logged Current's
explicit Btrfs rejection; Begin Installation stayed disabled, no post-install
marker appeared, and `disk-map.json` reported all 68,719,476,736 bytes as
`present=false`, `zero=true`, `data=false`. This is allocation evidence, not a
separate block-I/O trace. The unchanged harness source was `438f2579`.

### Combined-fix server observations and command-path follow-up

[Fedora run 39539802663](https://github.com/Pelagians/Current/actions/runs/39539802663)
passed the complete server flow, including enforcing SELinux, destination
completion/resume and authenticated bootstrap rollback.

[Alma 9 run 39539797589](https://github.com/Pelagians/Current/actions/runs/39539797589)
booted the signed Alma 9 destination on kernel `5.14.0-687.58.1.el9_8.x86_64`.
The XFS blocker is resolved: both filesystems mounted, and Alma's
`xfsprogs-6.4.0-7.el9` inspected `/sysroot` and `/boot`. SELinux was enforcing;
account/data/network-profile retention and registry connectivity passed. The
previous-boot journal records successful SELinux refresh and finalization.

The flow then exposed a separate completion-command issue: `sudo current setup
status` reported `sudo: current: command not found`. The shared setup layer now
installs the existing command implementation at `/usr/bin/current` as well as
its legacy location. This avoids dependence on a distribution's sudo secure_path
or mutable `/usr/local` population without changing sudo permissions. Destination
images and bootstrap must be rebuilt, and the full flows rerun before claiming
completion/rollback qualification for Alma 9. Additional VM diagnostics record
both command locations and sudo's actual PATH.

[Alma 10 run 39539800249](https://github.com/Pelagians/Current/actions/runs/39539800249)
also booted its signed destination. Its previous-boot journal records SELinux
policy refresh in 1337 ms and successful finalization. Destination enforcement,
XFS inspection with `xfsprogs-6.16.0-1.el10`, retained account/data/network and
registry access passed. Both bootstrap drop-in absence checks passed. It then
hit the same `sudo current` command-lookup failure; completion/rollback were not
reached. The standard-path command fix is shared across both Alma versions.

The command-path rebuild's [existing publication workflow 39541158494](https://github.com/Pelagians/Current/actions/runs/39541158494)
subsequently passed the live Alma 9 NVIDIA transaction prerequisite on its native
x86_64 runner, as well as all runtime and image tests. This resolves the local
container-runtime verification limitation for package transactions; it does not
qualify physical NVIDIA hardware. The existing complete native matrix and signed
multi-architecture publisher are retained for the command-path image update.

The old-candidate [command-path diagnostic 39541164363](https://github.com/Pelagians/Current/actions/runs/39541164363)
confirmed the cause: `/usr/local/bin/current` existed and was executable, but
`/usr/bin/current` was absent and sudo's actual PATH was
`/sbin:/bin:/usr/sbin:/usr/bin`. This was a sudo lookup failure, not a missing
setup backend. The correction supplies the command on that standard path and
leaves sudo's permissions and search policy unchanged.

### Superseded command-path correction: native ISO receipts

Both native jobs in [run 39541161544](https://github.com/Pelagians/Current/actions/runs/39541161544)
passed at product source `2d3b0b61c0a723e5a4121dca2075d63a57e5c17a`.
Both archived receipts were independently read and their architecture, immutable
bootstrap digest and embedded-source binding verified. These artifacts were later
superseded by the recovery-tool compatibility correction below.

| Architecture | ISO SHA256 | Artifact |
| --- | --- | --- |
| x86_64 | `f99beee82dbfdad0b6a95911de0e579a81504b11c8669d1d879eec5985eaad88` | [12320061655](https://github.com/Pelagians/Current/actions/runs/39541161544/artifacts/12320061655) |
| aarch64 | `02eaf646909688ee4557f54b32903df91292b77b3ac70e40a4997668ff178a9c` | [12319957146](https://github.com/Pelagians/Current/actions/runs/39541161544/artifacts/12319957146) |

Signed native bootstrap payloads:

- x86_64: `ghcr.io/pelagians/current-bootstrap-x86_64@sha256:368e4475a9d56dee212a858518b4e3c40c996714f19bae6f69f09e8b94a2f430`
- aarch64: `ghcr.io/pelagians/current-bootstrap-aarch64@sha256:a00051fa02ada507fcdddccd56a45e245ae8ac06d93b64afbde42e316551f5bd`

The Fedora base and image-builder pins are unchanged. ISO digests differ from
GitHub archive digests. Artifact retention is seven days. ARM boot qualification
is still required independently of these successful native builds.

That ISO also passed [Btrfs rejection run 39542388652](https://github.com/Pelagians/Current/actions/runs/39542388652),
harness `ad4303b7`, with its exact `f99beee8...` ISO checksum. The original
Anaconda welcome screen and rejection summary were visually inspected. Current's
validator reported Btrfs errors, Begin Installation remained disabled, and the
entire 64 GiB disk remained unallocated. The receipt now states that allocation
result precisely rather than claiming a separate history of block writes.

### Alma 9 recovery-tool compatibility: atomic extent exchange

The read-only [probe run 39544426326](https://github.com/Pelagians/Current/actions/runs/39544426326)
booted Alma 9 successfully but its `xfsprogs-6.4.0-7.el9` repair tool rejected the
clean, unmounted filesystem fixture created by Fedora with `parent=0`:

```text
Superblock has unknown compat/rocompat/incompat features (0x0/0x0/0x40).
Found unsupported filesystem features. Exiting now.
```

The installer now disables atomic extent exchange too: `-nparent=0 -iexchange=0`
at the XFS formatter. Fedora's mkfs reports `parent=0, exchange=0`, and a disposable
regular-file check reduced incompatible flags from `0x6b` to `0x2b`; its current
repair tool passed a read-only scan. The installed root and `/boot` must use this
same profile, and the full VM flow now probes the destination's repair tool with
`xfs_repair -n -f` on a clean disposable file. This checks feature recognition;
it is not a corruption-recovery drill on the installed root filesystem.

Existing filesystem feature bits are never rewritten. Earlier `parent=0, exchange=1` artifacts boot Alma 9 but remain unsuitable
for qualification with its bundled recovery tools. Native ISOs are rebuilding;
destination code is unchanged from the ongoing `2d3b0b61` publication.


### Final XFS recovery-compatible native ISO receipts

Both native jobs in [run 39545861516](https://github.com/Pelagians/Current/actions/runs/39545861516)
passed at installer source `ef173594cfddf5a68a5cb9f12ef829672476262c`.
Both archived receipts were independently checked for revision, architecture,
immutable bootstrap payload and embedded-source binding. Subsequent changes are
qualification assertions, workflow inputs and documentation, not product code.

| Architecture | ISO SHA256 | Artifact |
| --- | --- | --- |
| x86_64 | `0003f27fb65832308ea3632528abfd01f9332db70e804bce2ef7cb5d029b053f` | [12321783886](https://github.com/Pelagians/Current/actions/runs/39545861516/artifacts/12321783886) |
| aarch64 | `fb2efe82e5e35e2f641d8f16467c4e4965968b82dfcaad7c9cc68b7098a0d2c4` | [12321941605](https://github.com/Pelagians/Current/actions/runs/39545861516/artifacts/12321941605) |

Signed native bootstrap payloads:

- x86_64: `ghcr.io/pelagians/current-bootstrap-x86_64@sha256:49d15b4fa05856592b0d67197be86350558b74bf6a87679394f32ed1afeb4cbd`
- aarch64: `ghcr.io/pelagians/current-bootstrap-aarch64@sha256:9d3e723dd946f4280c166be62651f710ce5c9d1a1445ac363dd23a1712d006ad`

The Fedora base and image-builder pins are unchanged. These are ISO hashes, not
GitHub ZIP hashes. Artifacts expire after seven days. Native ARM assembly does not
establish ARM boot qualification.

The final ISO passed [Btrfs rejection run 39547374723](https://github.com/Pelagians/Current/actions/runs/39547374723),
using harness `7eaf9e1f0e2be96c4c07974b136a1e25f6a4c00d` and the exact
`0003f27f...` checksum above. The original graphical welcome screen and rejection
summary were visually inspected. Anaconda logged Current's explicit Btrfs
validation errors, Begin Installation remained disabled, and the entire
68,719,476,736-byte virtual disk remained unallocated. This is allocation evidence,
not a separate block-I/O trace. No destination switch occurs in this scenario.


### Final destination publication and server qualification

[Run 39541158494](https://github.com/Pelagians/Current/actions/runs/39541158494)
completed successfully: all 45 native image builds, repository/prerequisite
checks and the signed index publisher passed (51 jobs total). The publisher
verified and published all 24 image indexes, preserving ARM compatibility aliases.
The final destination source is `2d3b0b61c0a723e5a4121dca2075d63a57e5c17a`,
with the shared `/usr/bin/current` command correction. Subsequent product changes
only affect installer XFS formatting; use the final `ef173594` ISO above.

The qualification channel is `br-codex_unified-installer`. The earlier `pr-29`
candidates lack the command-path correction and are superseded for these tests.
The publisher's actual native server digests match the build receipts:

| Destination | x86_64 native digest |
| --- | --- |
| `alma10-server` | `sha256:b4245ea1bc7b3526b64972b8dda7f92eb8bd43c3e40ab64dd35b54cf35724f7f` |
| `alma9-server` | `sha256:ebeaf297f4a26877d7ba646b010997663f11d14f172443256a446234e45f38ae` |
| `fedora-server` | `sha256:08fbf66d2e348a41c789dc1d126a4fcf5efc7ea9e02ac12169a977f560d8446e` |

[Alma 9 final run 39824369788](https://github.com/Pelagians/Current/actions/runs/39824369788)
passed the entire server flow with harness
`d0be48e4a9a6e4a260a5f4de86716644578b23c6` and the exact final ISO checksum.
The serial log confirms `parent=0, exchange=0` on both installed XFS filesystems
before switching. Alma 9 booted the expected native digest, kept SELinux enforcing,
and `xfsprogs-6.4.0-7.el9` completed all read-only fixture scan phases with exit 0.
The previous-boot journal records successful SELinux refresh (1374 ms), finalization
and bootloader update. Root remount completed successfully. The bootstrap-only
PATH drop-in was absent on the destination, `/usr/bin/current` was present, and
sudo resolved the command using Alma's unchanged search policy. Retained account,
data and NetworkManager profile checks, registry access, explicit completion,
completed resume and authenticated rollback all passed. The original graphical
Anaconda and bootstrap rollback screenshots were visually inspected.

The same serial log includes journald's “corrupted or uncleanly shut down,
renaming and replacing” messages across the Alma 9 transition and rollback, and
Alma 9 shutdown reported busy loop/DM devices before continuing the reboot. The
previous-boot finalizer journal remained readable and the asserted flow passed.
These messages are retained as diagnostic limits: journal integrity across
versions and clean device teardown need separate investigation. The clean-file
`xfs_repair -n` check does not establish crash or corruption recovery of the
installed root filesystem.

[Fedora final run 39824414128](https://github.com/Pelagians/Current/actions/runs/39824414128)
passed the same complete server flow with the final ISO and harness. The booted
native digest matched the publication receipt, SELinux remained enforcing,
`xfsprogs-7.1.1-1.fc44` passed the read-only fixture scan, and account/data/network
retention, explicit completion, completed resume and authenticated rollback passed.
The finalizer journal records successful policy refresh (2297 ms) and bootloader
update. Original graphical Anaconda and rollback screenshots were visually checked.

[Alma 10 attempt 39824394236](https://github.com/Pelagians/Current/actions/runs/39824394236)
was cancelled during runner setup after prolonged Ubuntu package downloads.
Its completed log shows slow transfers from `azure.archive.ubuntu.com`, not a
Current install failure; QEMU was still downloading and no VM had started.
A fresh run uses identical ISO, destination channel and harness inputs.


[Alma 10 final run 39826727232](https://github.com/Pelagians/Current/actions/runs/39826727232)
passed the complete flow after runner preparation finished. It used the same
`ef173594` ISO and `d0be48e4` harness as the other final server runs. The booted
native digest matched `b4245ea1...` with `containerPolicy` verification. The journal
records SELinux policy refresh in 1441 ms, successful finalization and bootloader
update. Bootstrap and destination enforcement checks passed; the bootstrap-only
PATH drop-in was absent from the destination. Both installed XFS filesystems had
`parent=0, exchange=0`; `xfsprogs-6.16.0-1.el10` passed the read-only fixture scan.
The standard-path command, retained account/data/network, registry access,
explicit completion, completed resume and authenticated rollback all passed.
Original graphical Anaconda and bootstrap rollback screenshots were visually
inspected. Root remount also completed successfully.

The Alma 10 run's bootstrap audit includes a `PAM:setcred` failure for
`systemd-executor` both before the initial switch and after rollback; normal
console login and sudo authentication succeeded. This predates the transition
and is not evidence of the fixed SELinux finalizer failure. User-manager/session
health is not asserted by this server harness and needs separate qualification,
alongside the Alma 9 journal/device-detach diagnostics above. No speculative PAM,
SELinux-policy or shutdown override was introduced to suppress these messages.

These results qualify the recorded server flows and pinned digests on disposable
x86_64 UEFI/KVM machines with Secure Boot disabled. They do not promote the
compatibility catalogue to universal hardware or driver qualification. Test-only
Kickstart answers automate storage/user input; manual Anaconda interaction,
separate-home layouts, graphical sessions, physical GPUs, Secure Boot, ARM UEFI
boot and crash/corruption recovery remain open. A completed receipt is historical
after rollback, as documented in the recovery section. PR #29 remains draft.

### Journal, shutdown and session follow-up

The diagnostic harness now captures journal headers and `journalctl --verify`,
PAM configuration, user-manager status, loop backing files, LVM mappings and the
installed dracut shutdown service/script. It asserts execution of a transient
user service and retention of checkpoint messages across destination boot and
rollback. Alma 9 also receives an ordinary destination reboot to separate
cross-version behavior from routine shutdown. These probes run only inside the
fresh disposable VM; they do not change authentication or shutdown policy.

Upstream's journal warning is broader than its wording suggests:
[`journal_file_open_reliably`](https://github.com/systemd/systemd/blob/v259/src/shared/journal-file-util.c)
also emits it for `EPROTONOSUPPORT`. The
[252 writer](https://github.com/systemd/systemd/blob/v252/src/libsystemd/sd-journal/journal-file.c)
refuses unknown compatible flags for writing, while the
[259 writer](https://github.com/systemd/systemd/blob/v259/src/libsystemd/sd-journal/journal-file.c)
requires its current header size and `TAIL_ENTRY_BOOT_ID` behavior. Thus a format
transition can rotate a readable journal in either direction. The warning alone
cannot establish data corruption or a successful integrity check; retained
headers, verification results and cross-boot messages must support the diagnosis.
Do not delete archived journals or disable persistent logging to hide it.

The bootstrap's `PAM:setcred` audit failure also needs a narrower interpretation:
[systemd's executor](https://github.com/systemd/systemd/blob/v259/src/core/exec-invoke.c)
explicitly treats failed credential establishment as nonfatal before opening the
PAM session. Successful console authentication alone does not qualify the user
manager. The new user-service checks cover that gap without installing a PAM
bypass; graphical desktop sessions still require their own qualification.

The earlier final runs contain busy LVM-device warnings on **all three** lanes,
not only Alma 9; Alma 9 additionally reports a busy loop device. Each serial log
records filesystem unmount and sync before reboot, but does not establish full
device teardown. The Alma 9 run also contains a bootstrap dracut shutdown failure
followed by its cleanup handler. Its green stop message is insufficient evidence
that initramfs restoration succeeded. Keep shutdown qualification open until
backing-device and restore diagnostics explain these paths. XFS remains the
installation default throughout this investigation.

The first diagnostic attempt,
[Fedora run 39834853697](https://github.com/Pelagians/Current/actions/runs/39834853697),
exposed a harness parsing error before staging: an OSC 3008 shell-control sequence
preceded the real `bootstrap` journal marker. The marker was present; both
journals verified successfully and the transient user service exited 0. Harness
`c538bf1576aa3c68fe33287d23ed833dc34f1962` strips terminal framing only when
comparing marker text and has a regression test that also rejects markers present
only inside a control sequence. Raw diagnostic logs remain intact. The two Alma
attempts using the older harness were superseded during runner preparation.
Repository validation at that diagnostic revision totaled 150 tests (77 runtime, 73 image).

[Fedora diagnostic run 39836502956](https://github.com/Pelagians/Current/actions/runs/39836502956)
passed the complete flow with the original final ISO and harness `c538bf15`.
Bootstrap, Fedora destination and rollback each passed journal verification,
checkpoint retention, user-manager/default-target checks and a transient user
service. Their previous-boot journals reveal the actual restore error:
`No initramfs image found to restore!`, followed by dracut's exit status 1.
Filesystem sync/reboot and data retention passed, but clean shutdown teardown
was therefore not qualified by that successful server-flow result.

Read-only inspection of the checksum-verified bootstrap OCI initramfs layer
`sha256:4f2d8c92f7afd7dc56896aabc3e280ff82825d5b483bc9d1387b3a6cebbdf4e4`
found `/usr/lib/modules/7.2.11-200.fc44.x86_64/initramfs.img`. The running Fedora
restore script searches for `modules/<kernel>/initrd`, not that bootc filename.
The build now adds a relative `initrd -> initramfs.img` link after generation,
through `layers/shared/initramfs.yml` in the bootstrap and destination recipes.
It preserves an existing valid vendor initrd, rejects missing/empty generated
images and dangling/invalid vendor entries, and does not replace dracut's
unpacking, labeling or pivot logic. The helper is build-only: no persistent
bootstrap configuration or boot-time symlink-management service is installed.
Four isolated fixture tests cover multiple kernels/architectures, regeneration,
idempotence and vendor-file preservation, bringing local validation to 154 tests.
Runtime qualification of this lookup correction is recorded separately below.

The verified original initramfs also contains the executable top-level `shutdown`
script and `usr/bin/bash`; the lookup error is not evidence that the shutdown
payload was omitted. The strengthened harness requires journal verification to
exit successfully and, after completing the full server flow, checks the serial
log for each installed-OS shutdown pivot and any final device-teardown failure.
It excludes the installer runtime's own shutdown. A busy device on an initial
unmount pass is permitted if the shutdown initramfs subsequently takes over;
giving up before reboot fails qualification. The acceptance regression test
brings the current local test total to 155 (77 runtime, 78 image).

The first rebuild attempt,
[39839233518](https://github.com/Pelagians/Current/actions/runs/39839233518),
failed before image construction on both architectures: Quay returned
`manifest unknown` for the previously pinned Fedora base `e6fffeed...`.
The bootstrap and installer-runtime defaults were refreshed together to
`quay.io/fedora/fedora-bootc:44@sha256:dc1055df531e11ea6753af22414cb7ff217023e93d68cca3f92198df6214f9ee`.
The resolved index includes both supported native platforms; their metadata
identifies bootable bootc Fedora `44.20261022.0` images. This is a new input, so
previous ISO results do not qualify the rebuilt artifact. Pinning alone does
not guarantee upstream retention; long-lived reproducibility also requires
retaining the referenced base images and package inputs.

The immutable Alma 9 baseline's packaged restore script was also read from its
checksum-verified component layer
`sha256:8c141cad7b793b3bf871136db2a003be94bd4337f712ad8193663492f2c51fba`.
It already carries the corrected BLS-directory conjunctions and recognizes
`/lib/modules/${KERNEL_VERSION}/initrd`. No backport or rewrite of that older
script is needed for the filename mismatch. This static contract check supports
testing the same relative-link correction on Alma 9; it does not replace a
booted shutdown test.

The replacement native ISO build
[39839642466](https://github.com/Pelagians/Current/actions/runs/39839642466)
succeeded for x86_64 and aarch64 at source
`6f48c73103cb8b6174cd82f7681b52338ad1589e`. Its receipts bind each embedded OCI
source to the bootstrap digest below; the image-builder CLI remains pinned to
`sha256:b35d715cd67099355b9e2ee022e1f73333b917d5a1a594f01b6a82c366dc10d1`.

| Architecture | ISO SHA-256 | Bootstrap native digest |
| --- | --- | --- |
| x86_64 | `f37441b3c596187841a79024cb7ca857f23878c8e1c9c5d3ecfef3c7e81eb1e7` | `sha256:1f22f35b215bb998ee8da5e8a52be72fd94cd2a032e61e5afe3fce955bd429b1` |
| aarch64 | `56753bcc25ba7526ecbcb820658afdc2cacb79be8fbc71a563e2c31d0a2e9ad6` | `sha256:8c14317833d7539ef34eea363edf29e5369be7458d16caaefe46d6274673c107` |

These builds establish artifact creation, not shutdown or ARM boot qualification.
The new x86_64 Btrfs rejection run is
[39842155680](https://github.com/Pelagians/Current/actions/runs/39842155680).
Native destination rebuilding/signing is tracked by
[39839224205](https://github.com/Pelagians/Current/actions/runs/39839224205),
source `01abb3d8`; the existing all-image publication gates remain in force.
Harness `87544ddf` additionally rejects dracut old-root unmount failures and final
device-mapper removal errors after a successful shutdown pivot. The 16 targeted
installer tests passed after that assertion change; the total remains 155.

[Alma 9 diagnostic run 39836506525](https://github.com/Pelagians/Current/actions/runs/39836506525)
completed the baseline flow, including an ordinary Alma 9 reboot and rollback.
The running versions were Fedora systemd `259.10-1.fc44` and Alma systemd
`252-67.el9_8.6.alma.1`. Fedora wrote 272-byte headers with
`TAIL_ENTRY_BOOT_ID`; Alma wrote 264-byte headers without that flag. Alma rotated
the two Fedora journals and could read their checkpoint messages, but its
verifier reported `Operation not supported` for those two archived files.
The Alma-created journals passed verification. The ordinary Alma reboot did not
add another format-rotation warning. After rollback, Fedora verified all six
persistent files, including both original Fedora archives and both Alma archives;
all checkpoint messages survived. This supports format incompatibility rather
than corruption for these recorded warnings. It does not make Alma's verifier
capable of checking newer-format archives.

The harness therefore records each journal result explicitly. Only an archived
persistent journal reporting exactly `Operation not supported` may be deferred
at the Alma 9 checkpoints. Rollback must successfully verify every deferred path;
missing archives, other failures, current-file failures and incomplete output
fail the run. Regression fixtures cover these cases, and the classifier was also
checked against the captured four-stage Alma 9 evidence. No logs are deleted,
rewritten or excluded from verification. Local validation now totals 156 tests
(77 runtime, 79 image; 17 targeted installer tests passed).

All four Alma 9 checkpoints passed the user-manager/default-target and transient
user-service assertions. Its old shutdown still failed: without the module
`initrd` filename, the packaged restore script fell through to a nonexistent ESP
path and tried multiple decompressors on that missing file. These are not
independent evidence of compressed-image corruption. The shared filename fix
puts the generated initramfs before that fallback; its rebuilt boot test remains
required.

[Alma 10 diagnostic run 39836513189](https://github.com/Pelagians/Current/actions/runs/39836513189)
passed the baseline flow against native digest `b4245ea1...`. Its systemd
`257-23.el10_2.2.alma.1` shares the 272-byte journal header and
`TAIL_ENTRY_BOOT_ID` flag with this bootstrap. All persistent journals verified
at bootstrap, destination and rollback, and no format rotation was required.
User-manager/default-target and transient user-service checks passed at each
checkpoint. Both recorded shutdowns nevertheless failed dracut restoration with
`No initramfs image found to restore!`, matching the Fedora lookup defect.

Together the three diagnostic runs qualify authenticated server user services
for the recorded baseline images. They do not establish graphical desktop
session health. The bootstrap PAM credential audit warning is retained, with
no authentication-policy bypass introduced. The rebuilt destinations and stricter
shutdown assertions are still a separate qualification requirement.

Native publication run `39839224205` attempt 1 was cancelled after its NVIDIA
package preflight stayed in the same step for about 40 minutes without package
diagnostics. No destination publication had started. Attempt 2, at the same
`01abb3d85a097c8357de4625f10fbb01e9239445` source, passed the unmodified preflight
and started the full native build matrix. The cancellation log does not establish
the underlying delay's cause; no package/signature gate was bypassed.

[Bootstrap reboot run 39844392674](https://github.com/Pelagians/Current/actions/runs/39844392674)
uses harness `e0b92b3aa424832b0066740b5066e40bbe2b984d` and the replacement ISO.
This isolated scenario installs through Anaconda, authenticates and pauses the
wizard, then checks an ordinary bootstrap reboot, journal verification, user
services, retained networking/data and shutdown teardown. Its separate
`passed-bootstrap-reboot` result never counts as destination-flow qualification.
It allows investigation of the bootstrap fix while destination publication is
pending. Full server flows still require the signed native publication to pass.

[Rebuilt-ISO Btrfs rejection 39842155680](https://github.com/Pelagians/Current/actions/runs/39842155680)
passed on checksum `f37441b3...` with harness `71d41a81`. The original ISO booted
graphical Anaconda, the actual storage validator rejected Btrfs, Begin
Installation stayed disabled and the 64 GiB virtual disk remained entirely
unallocated. Both the original welcome screen and disabled-installation screen
were visually inspected. This requalifies storage rejection for the refreshed
installer base; it does not replace an installed shutdown test.

That runner downloaded 53.1 MB of test-tool packages in 24 minutes 8 seconds.
Subsequent headless QMP runs install only required dependencies, with firmware,
NIC ROMs and English OCR data explicit, rather than optional GUI/audio and extra
storage backends. This changes only disposable runner preparation, not the ISO
or installed systems. The full reruns validate this smaller tool set.

The isolated bootstrap run `39844392674` passed. Its receipt records one required
shutdown and one successful pivot, with no finalization failures. The raw serial
log then records `Unmounted /oldroot.` and device-mapper/MD teardown before the
next boot. Both system and user journals verified at both checkpoints; user
services, retained network hashes/data, enforcing SELinux and authenticated
setup resume passed. The initial systemd DM-busy messages still occur while the
old root is in use; they are followed by successful shutdown-initramfs teardown,
not the previous final give-up. This establishes the lookup correction on the
recorded bootstrap UEFI/KVM reboot, not on destination images or ARM hardware.

The rebuilt bootstrap log is not warning-free. The nonfatal executor
`PAM:setcred` audit still appears, while the same login's user manager and
transient service pass. Both boot checkpoints report zero failed system and
user units. Other retained base/VM messages concern NFS state directories in
the initramfs, read-only `/usr/local/sbin` tmpfiles creation, missing mDNS NSS
support, no-swap oomd behavior, virtual optical/thermal devices and host-exposed
CPU mitigation capabilities. Their separate functionality is not qualified by
this local-root server test. No service, security policy or journal filter was
changed merely to silence them; this result is not a claim of a warning-free
base image or host microcode qualification.

The rebuilt x86_64 server receipts from native run `39839224205`, attempt 2,
record source `01abb3d85a097c8357de4625f10fbb01e9239445` and these immutable
digests. Full-flow boot evidence must match these receipts after publication.

| Destination | Native digest |
| --- | --- |
| fedora-server | `sha256:1b89278ed5ecfba424528e4015bbceff2ed9814bca1be1ab807a8cc1ec0da4d5` |
| alma10-server | `sha256:617184c17308521ff680ef6255e811736f95d9cbebd45a75e0d7598117eaf906` |
| alma9-server | `sha256:c2d55be81b9a857d643f867f5fc273e0cebeaa3b9e10091f52f23cb6382e6243` |

[Alma 9 candidate flow 39854335051](https://github.com/Pelagians/Current/actions/runs/39854335051)
passed with harness `3c0020a12ba22e43108307f5bda3abb953841313` and the replacement
ISO. While shared-index publication continued, this additional diagnostic used
the existing native candidate tag
`br-codex_unified-installer-run-39839224205-2-amd64-9`; signature enforcement and
all backend checks remained enabled. Its staged/booted digest matched `c2d55be8...`
from the receipt above. It did not advance or bypass the shared publication
channel; the normal shared-reference runs remain separate gates.

All three installed-OS reboots pivoted into the shutdown initramfs, unmounted
`/oldroot` and disassembled the device mappings, with no final teardown failure.
Alma 9's vendor dracut prints successful unmounts with a `Warning` prefix, sometimes
through both kernel and console output. That text is a success confirmation, not
an unmount error. The acceptance helper now requires an old-root unmount in each
pivot segment, so duplicate lines cannot hide a missing unmount in another
reboot. Its regression test and the captured bootstrap/Alma 9 logs pass this
stronger assertion.

Journal format rotation still occurred across distribution versions despite
clean shutdown. Alma's two unsupported Fedora archives were deferred explicitly;
Fedora verified all six retained persistent journals after rollback. All
checkpoint messages and user services passed, including the ordinary Alma 9
reboot. The complete flow also passed XFS repair-tool recognition, enforcing
SELinux, retained account/data/network, real registry failure/retry, explicit
completion and completed resume. This confirms the shutdown correction for the
recorded Alma 9 candidate; it is not physical hardware or shared-reference
publication qualification.

### Final shared-reference shutdown qualification — 2026-10-22

[Native publication 39839224205](https://github.com/Pelagians/Current/actions/runs/39839224205)
at `01abb3d85a097c8357de4625f10fbb01e9239445`, attempt 2, completed successfully:
all 51 jobs passed, including 45 native image builds and the publisher. The
publisher logged all 24 shared indexes, preserving native ARM compatibility
aliases and the existing signature checks. The three server digests above are
therefore available through the normal `br-codex_unified-installer` channel.

The final three flows use harness
`3cac452cda50f4ab9ffed46dff30424943f80806`, replacement ISO run `39839642466`,
ISO source `6f48c73103cb8b6174cd82f7681b52338ad1589e` and x86_64 checksum
`f37441b3c596187841a79024cb7ca857f23878c8e1c9c5d3ecfef3c7e81eb1e7`.
Changes after the image/ISO source revisions affect documentation and the VM
workflow, harness and tests; they do not change the installed product content.

The first final shared-reference Alma 9 run
[39859737533](https://github.com/Pelagians/Current/actions/runs/39859737533)
booted the correct signed destination, but failed at destination journal
verification. In addition to the known unsupported Fedora archives, the live
Alma system/user journals reported `Bad message`, including an unused data
object and invalid entry reference. The bootstrap shutdown had already pivoted
and unmounted `/oldroot` successfully. This failed run does not qualify the full
flow and must not be treated as another unsupported-format exception.

The upstream [online verification race #27532](https://github.com/systemd/systemd/issues/27532)
describes this invalid-entry failure while data objects and entries are being
appended. [Report #35916](https://github.com/systemd/systemd/issues/35916) includes
systemd 252 and similar invalid hash-entry failures. Our captured journals were
ONLINE at verification, so this is a plausible explanation, not proof that the
discarded VM's files were intact. The previous native-candidate Alma 9 run had
passed against the same immutable image.

The test now records online verification as a diagnostic, writes its checkpoint,
synchronizes and normally rotates the journal, then verifies **all closed
persistent archives** and reads checkpoint markers from those archives. This
uses the documented [journalctl rotation and file-selection interface](https://www.freedesktop.org/software/systemd/man/255/journalctl.html).
There is no vacuuming, journal deletion, repair, logging disablement or installed
configuration change. A corrupt archive still fails; only `Operation not
supported` on an Alma 9 persistent archive can be deferred, and every exact
path must pass after rollback. Normal `.journal` archives and abnormal
`.journal~` archives are both retained and checked. Newly opened files still
being written are excluded from the structural assertion; their records enter
the next checkpoint's closed archives. The affected Alma 9 full flow is rerun with this
corrected measurement procedure.


[Fedora 39859729342](https://github.com/Pelagians/Current/actions/runs/39859729342)
and [Alma 10 39859733771](https://github.com/Pelagians/Current/actions/runs/39859733771)
completed successfully with harness `3cac452c`. Each recorded two required
shutdowns, two initramfs pivots, two old-root unmounts and no finalization errors.
Both persistent journals verified at bootstrap, destination and rollback, with
no deferred files. At every checkpoint, system/user failed-unit lists were empty,
user managers were active with successful exit status and real transient user
services passed. Both booted native digests matched the published receipts with
`containerPolicy` signatures.

Their complete flows also passed original graphical Anaconda startup, XFS
installation, authenticated setup launch/pause/resume, real disconnected-network
failure/retry, signed staging, enforcing destination boot, retained account/data/
network, clean-file XFS repair-tool recognition, completion/resume and rollback.
The original graphical installer screenshots and rollback screen were visually
inspected. Alma 10's finalizer PATH correction remained bootstrap-only and SELinux
policy finalization succeeded. These are completed replacement-artifact results;
the separate Alma 9 measurement correction does not change their product content.


[Alma 9 rerun 39861600155](https://github.com/Pelagians/Current/actions/runs/39861600155)
passed the full shared-reference flow with harness
`b648ff8ca00ffcf70974ed55ffb75850105c914c`, the same replacement ISO and the same
signed native destination `c2d55be8...`. It recorded three required reboots,
three shutdown-initramfs pivots, three old-root unmounts and no final teardown
errors. Its ordinary Alma 9 reboot, enforcing SELinux, XFS repair-tool recognition,
retained account/data/network, completion/resume and authenticated rollback passed.
All four checkpoints had zero failed system/user units, active successful user
managers and passing transient user services. The original graphical Anaconda
screenshot was visually inspected.

Closed persistent archive verification produced these exact counts:

| Checkpoint | Passed archives | Deferred Fedora archives |
| --- | --- | --- |
| Bootstrap | 2 | 0 |
| Alma 9 destination | 2 | 4 |
| Ordinary Alma 9 reboot | 4 | 4 |
| Fedora bootstrap rollback | 12 | 0 |

The four unsupported paths were included among the twelve successful rollback
verifications. At each checkpoint the post-rotation header inventory exactly
matched the passed/deferred file set, contained no ONLINE files, and retained
every pre-rotation persistent journal file ID. Thus rotation did not substitute
empty files or drop earlier records from the check. All checkpoint messages were
read from the verified archive set. This establishes integrity of the recorded
rerun's retained archives, not the discarded first attempt's active files.

Current completed full flows, all using ISO run `39839642466` and the normal
`br-codex_unified-installer` shared channel:

| Distribution | Run | Harness | Installed-OS reboot teardowns |
| --- | --- | --- | --- |
| Fedora | [39859729342](https://github.com/Pelagians/Current/actions/runs/39859729342) | `3cac452c` | 2/2 |
| Alma 10 | [39859733771](https://github.com/Pelagians/Current/actions/runs/39859733771) | `3cac452c` | 2/2 |
| Alma 9 | [39861600155](https://github.com/Pelagians/Current/actions/runs/39861600155) | `b648ff8c` | 3/3 |

Local validation remains 156 passing tests (77 runtime, 79 image); the 79 image
tests were rerun after the journal measurement change, including rejection of
corruption in both archive naming forms. Actionlint passed both installer/VM
workflows, and `git diff --check` passed. Later documentation-only commits do
not change these product artifacts or test harnesses.

XFS remains the default and the PR remains draft. Initial pre-pivot device-busy
messages, cross-version journal rotation and nonfatal bootstrap credential audit
messages remain visible and explained. This is not a warning-free image claim.
Manual Anaconda storage/user interaction, separate-home/encrypted layouts,
Secure Boot enabled, desktop sessions, physical GPUs, ARM UEFI hardware and
crash/corruption recovery remain unqualified. Apple Silicon/Asahi is unsupported.
