# COSMIC native repair candidates

These source patches address failures reproduced during PR #29's
disposable x86_64 UEFI qualification. Runtime acceptance is recorded in the
[workstation qualification ledger](../../docs/maintainers/workstation-rebase-qualification.md).
Build success alone does not establish their effect.

- The portal patch replaces an unrecoverable Wayland-dispatch panic with a logged
  unsuccessful process exit. It preserves native service recovery and error
  visibility; it does not turn disconnects into successes or disable coredumps.
- Native 1.9 and 1.12 welcome specify an initial size within its existing maximum limits.
  The vendor default initial size is 1024×768, larger than the application's
  900×650 maximum. Its content scrolls within the available height while native
  Back/Next/Finish remain outside the scroll area. No completion marker,
  fullscreen shortcut, resolution change or user preference reset is involved.
- In [Alma 10 welcome run 52039050481](https://github.com/Pelagians/Current/actions/runs/52039050481),
  Finish wrote the marker but the app then crashed in `wl_proxy_destroy` as the
  main thread exited. The stack and disconnected SCTK sender match
  [libcosmic issue 1490](https://github.com/pop-os/libcosmic/issues/1490).
  The Alma 10 welcome RPM retains the vendored Iced worker handle, sends a
  shutdown action to wake the event loop, and joins the worker before dropping
  winit's owning display. Waiting for sender disconnection alone can hang
  because windows also own sender clones. Late window destructors no longer
  require a live receiver. Worker errors remain logged and panics propagate.
  Verify fresh Finish, successful service exit, and no core in each guest,
  then verify the marker persists through rollback.
- Alma 9 and Alma 10's floating panel repaints its complete transparent surface instead of
  relying on preserved EGL buffer contents. Expanded panels retain damage
  tracking. This is a conservative candidate for the observed margin streaks,
  with a possible repaint cost, not a confirmed upstream root-cause fix.

- Alma 9 OSK reads the advertised keymap without changing its shared fd offset,
  removes only its optional final NUL, and rejects invalid or truncated data.
  This accommodates native libxkbcommon 1.0 buffer parsing without replacing the
  system library or guessing a keyboard layout. Native tests assert the actual
  mapped keysym as well as invalid input handling.

`sources.json` binds native source RPM checksums, upstream package versions and
signed immutable parent images. The rebuild retains the vendor's dependencies,
installation, licenses and test sections. Native `%autosetup` applies one
ordered diff per package. The release suffix is `.current1` except for
Alma 10 welcome `.current2`, which combines the layout and worker patches.
The worker patch updates precisely three previously pinned file hashes in
Iced's Cargo checksum manifest. Cargo uses the SRPM's
vendored dependencies with network access disabled. Source and repaired binary
RPMs accompany build receipts. Build dependencies exist only in disposable
containers; candidate payloads install only the repaired runtime RPMs.

Dispatch **current-builder** (`build.yml`) on the feature branch with
`cosmic_repairs_only=true`. This calls `test-cosmic-repairs.yml` without requiring
the new workflow to exist on `stable`. Nine native x86_64 package builds produce three signed isolated
bootc candidates under `br-repair-run-RUN-ATTEMPT`. The candidates retain the
standard image repository identity and setup API. Their test indexes contain
only x86_64; they do not qualify ARM or replace the normal multi-architecture
publication gate. Run the existing workstation UEFI harness against those
channels and bind `image_revision` to the repair workflow's exact source SHA.

Acceptance requires fresh native onboarding on all three distributions, repeated Alma 9/10 dock
captures after reboots, actual portal capture, normal shutdown diagnostics,
graphical login, cross-distribution staging and exact rollback. Original
1280×800 software virtio rendering, enforcing SELinux and XFS stay unchanged.
An absent panic alone does not establish clean session teardown. A clean frame
alone does not establish absence of an intermittent rendering defect.

For a retry after a builder-only change, `cosmic_repairs_seed_run` may identify a
completed repair run on the same repository/branch. Only present, unexpired RPM
artifacts are reused. The assembler rechecks every native source, parent,
patch and binary checksum against the current catalogue before building or
signing anything; it never reuses assembled candidate images. A changed repair
patch or source must be rebuilt rather than seeded with a mismatching receipt.

## Normal image integration

`bundle.json` pins the signed runtime and corresponding-source OCI bundles.
The shared COSMIC layer mounts the runtime bundle read-only and calls
`files/scripts/install-cosmic-repairs.py`. CI verifies its Current signature
before the native image build. Both published digests were independently
resolved without registry credentials. The runtime bundle is approximately
99.3 MiB compressed; the source bundle is not pulled into the finished image.
RPMs and build tools are not left in an image layer by the mount.

The installer validates every receipt, binary checksum, RPM identity and
installed native version before one offline DNF transaction. A changed upstream
version fails with an explicit review request; it is never silently downgraded.
The installed image retains the small receipts under
`/usr/share/current/cosmic-repairs/`. ARM explicitly retains native upstream RPMs,
so x86_64 repair evidence must not be advertised as an ARM repair.

To update, review the native source and patch, rebuild the affected RPM (matching
unchanged artifacts may be seeded), and verify the signed bundle and native RPM
receipts. Update both bundle digests and the shared layer reference together.
Experimental branch builds may run alongside signed candidate boot tests; both
candidate and normal-image boot flows must pass before promotion. Remove a local
patch only after the upstream replacement passes its corresponding regression
flow.
