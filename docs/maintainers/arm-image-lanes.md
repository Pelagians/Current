# ARM64 image candidates

See the [ARM64 installer VM results](unified-installer.md#arm64-aavmf-results)
for graphical Anaconda and Fedora server rebases with Secure Boot on.
Fedora to Alma 9 and Alma 10 to Fedora passed with Secure Boot off.
These results apply to the recorded AAVMF guests and digests.
The generic UEFI installer remains experimental. Apple Silicon/Asahi is unsupported.

The architecture split happens before the server/workstation split in CI.
`build.yml` calls `build-architecture.yml` once for x86_64 and once for aarch64.
The reusable workflow expands each architecture's server and workstation rows
from the single shipped TSV manifest. x64 uses `ubuntu-latest`; ARM64 uses
`ubuntu-24.04-arm`. Builds run natively, with an explicit `platforms` entry in
every recipe. There are 32 shared recipes for 60 native builds. CI passes exactly
one `--platform` to each native build, avoiding cross-CPU emulation. Public tags
are assembled after both architecture workflows succeed; see
[multi-architecture publishing](image-publishing.md). Existing `-arm64` references
remain compatibility aliases.

The manifest includes 28 ARM and 32 x64 candidates (60 total). Each row below provides
server, GNOME, COSMIC and KDE recipes, reusing the existing role, desktop and bootc layers:

| Distro | ARM driver lanes | Candidate count |
| --- | --- | --- |
| Alma 9 | standard, NVIDIA open | 8 |
| Alma 10 | standard, NVIDIA open | 8 |
| Fedora | standard, NVIDIA open, NVIDIA 580 | 12 |

Driver support requires package builds and hardware qualification. These are generic aarch64
bootc/UEFI candidates; they do not provide an Apple Silicon/Asahi hardware port
or physical board qualification.

## Package differences

ROCm installation is extracted into `layers/alma10/rocm.yml` and
`layers/fedora/rocm.yml`, included by shared recipes with x64-only transactions.
ARM skips these transactions: Fedora ARM metadata includes rocm-smi but does not include the
required rocminfo/rocm-hip-devel/rocm-opencl-devel set. The x64 package intent is
preserved. Intel microcode and thermald installation is conditional on x86_64
in the shared workstation substrate. Required ARM packages are not silently
skipped by a broad package fallback.

The first 32-image CI run built 19 images successfully. It exposed three missing
Alma ARM packages in the normal runtime repositories: Alma 9
`mesa-vulkan-drivers`, and Alma 10 `loupe` and `fprintd-pam` (required by the
native COSMIC greeter). Signed native builds exist in Alma's devel repository.
The experimental ARM recipes use small distro/role-specific layers to install
these packages before their normal shared transactions. Each transaction
restricts devel to the required package names and direct missing subpackages
(`glycin-loaders` or `fprintd`), verifies signatures with the base image's Alma
key and leaves no repository configuration installed. These layers exit before package/repository changes on x64; Alma 10 servers acquire neither desktop dependency.

Alma [describes devel as a build dependency repository](https://wiki.almalinux.org/repos/AlmaLinux)
and explicitly discourages runtime use. These ARM Alma lanes remain experimental
pending an appropriate runtime package source and boot qualification. Successful
candidate builds do not remove that limitation. Their architecture-guarded package layers are
`alma9/arm-core.yml`, `alma10/arm-gnome.yml` and `alma10/arm-cosmic.yml`.

Source inspection on 2026-09-30 confirmed:

- `quay.io/fedora/fedora-bootc:latest` and
  `quay.io/almalinuxorg/almalinux-bootc:10` publish arm64 OCI manifests.
- `ghcr.io/blue-build/cli:latest-installer` publishes arm64, and its native
  BlueBuild 0.9.37 binary can generate recipes on the development host.
- Fedora provides aarch64 GDM, COSMIC greeter and COSMIC session packages.
- Enterprise COSMIC publishes an Alma 10 `rhel+epel-10-aarch64` repository with
  its COSMIC stack and applets, plus `epel-9-aarch64` for Alma 9. The existing
  Alma source layer already computes that target from `uname -m`.
- Brave's ARM repository provides `brave-origin`; existing workstation app
  policy remains the same.

Alma 9 and Alma 10's native NVIDIA repositories provide `nvidia-open-kmod`
and matching driver/userspace packages for aarch64. Alma 9 additionally verifies
that `modinfo -k <image-kernel> nvidia` resolves an open module after the kABI
package scripts and depmod. NVIDIA's CUDA repository uses `sbsa`, rather than
`aarch64`, in RHEL ARM paths and repository IDs; the bootstrap maps them explicitly.

Fedora ARM open images use Negativo17's native Fedora repository. Its current
615 akmod source is open-only, and it supplies matching driver, workstation and
CUDA (`cuda` / `cuda-devel`, including nvcc) packages. This is an explicit ARM
source contract. Fedora x64 open images retain their existing NVIDIA repository
contract. The Fedora 44 NVIDIA SBSA repository itself still lacks the complete
driver set. NVIDIA's upstream open modules support aarch64 and Turing or later
GPUs; CPU support alone does not qualify every ARM board or GPU combination.

Fedora R580 on both CPUs and Fedora ARM open share an image-time akmod build.
The header transaction installs both `kernel-devel` and `kernel-devel-matched`
for the installed kernel's full version/release/architecture. If the matching
pair has left the runtime repositories, it fetches the official signed Fedora
Koji build using the installed kernel's signer. Downloaded package identities
must match, and DNF verifies signatures with `localpkg_gpgcheck=True`. Subsequent
transactions exclude kernel replacement: akmods must not pull a newer matched
pair and replace the base kernel. Module flavour, all five module files and
vermagic are verified before and after build-package cleanup. Open images retain
`kernel-headers`, which the CUDA compiler requires; the installed SDK packages
and nvcc version are checked after cleanup too. A compile-only CUDA probe verifies
the host compiler and headers without requiring a GPU or a separate cuda-gcc RPM.

Alma 9 ARM COSMIC also needs `fprintd-pam`, which is absent from Alma 9's ARM
runtime and devel repositories. `alma9/arm-cosmic.yml` restricts a transaction to
Rocky 9's signed native `fprintd`, `fprintd-pam` and `libfprint` packages from its
devel repository. The native installation succeeds with signature checks;
all other dependencies come from the image's normal repositories. No repository
configuration persists. This additional EL9 source remains experimental and
needs production-source and boot qualification alongside Alma's devel packages.

The remaining image-count asymmetry is Alma 9 proprietary R580. Four x64
images have no equivalent prebuilt ARM module-stream contract. ROCm's unavailable
ARM package set is another package-level difference. Server, GNOME, COSMIC and KDE
are otherwise represented for every included distro/driver lane.

Workstation CI builds retry once after a 30-second delay when a first build fails.
This covers COSMIC COPR HTTP 503 responses and GNOME COPR connection failures;
a second failure still fails CI, with both attempts' logs retained.

References: [BlueBuild platform selection](https://blue-build.org/reference/recipe/#platforms),
[GitHub ARM runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners),
[Enterprise COSMIC ARM repository](https://download.copr.fedorainfracloud.org/results/ligenix/enterprise-cosmic/rhel+epel-10-aarch64/),
[Brave ARM repository](https://brave-browser-rpm-release.s3.brave.com/aarch64/).
Driver metadata: [Alma 9 ARM](https://nvidia.repo.almalinux.org/cuda/9/aarch64/),
[Alma 10 ARM](https://nvidia.repo.almalinux.org/cuda/10/aarch64/),
[NVIDIA RHEL 10 SBSA](https://developer.download.nvidia.com/compute/cuda/repos/rhel10/sbsa/),
[Fedora R580 ARM](https://negativo17.org/repos/nvidia-580/fedora-44/aarch64/),
[Fedora open ARM](https://negativo17.org/repos/nvidia/fedora-44/aarch64/),
[NVIDIA open source CPU/GPU support](https://github.com/NVIDIA/open-gpu-kernel-modules),
[Rocky 9 devel ARM](https://dl.rockylinux.org/pub/rocky/9/devel/aarch64/os/),
[Fedora signed Koji builds](https://kojipkgs.fedoraproject.org/packages/kernel/),
[Fedora 44 CUDA SBSA](https://developer.download.nvidia.com/compute/cuda/repos/fedora44/sbsa/).

## Matrix and rebase compatibility

The TSV records `architecture` immediately after `job`, a shared `image` name
and an explicit `legacy-image` migration alias before `recipe`. Allowed values are
`x86_64` and `aarch64`. CI rendering requires an explicit architecture filter.
The updated `current rebase` filters to the running machine's architecture before
showing choices, then uses the shared image reference. It also accepts the
previous eight-column architecture matrix and the seven-column x86_64-only
matrix so updated clients can read the existing stable manifest during rollout.

Older clients reject the new header safely. Upgrade their current image with
`bootc upgrade` to install the updated picker before using the new matrix, or
use an explicit architecture-correct `bootc switch` reference. CPU architecture
cannot be changed through a desktop rebase. ARM candidates must pass builds and
boot qualification before being described as supported published deployments.

## Validation and qualification

```bash
bash scripts/validate-runtime-artifacts.sh
bash scripts/validate-image-matrix.sh
python3 scripts/render-image-matrix.py gha --architecture aarch64 server-images
python3 scripts/render-image-matrix.py gha --architecture aarch64 workstation-images
bluebuild generate --platform linux/arm64 recipes/images/server/fedora/server.yml
bluebuild build --platform linux/arm64 --no-sign recipes/images/server/fedora/server.yml
```

The architecture tests exercise the installed picker against synthetic sysfs
and CPU data with curl, fzf and sudo stubs. They cover name mismatches, GPU
filtering and all four Fedora ARM R580 references. Separate backend tests mock
bootc and registry metadata. The CUDA repository bootstrap uses isolated
curl, dnf and uname stubs.
The workstation helper's separate tests are architecture independent.

Local results on 2026-09-30, using native BlueBuild 0.9.37 and Podman:

- Fedora ARM server and COSMIC workstation full builds passed at `bd9c1978`.
  Their local image IDs are `f3994c0df506` and `3c2ad54c1bd1`, respectively;
  both report OCI architecture `arm64`. They were not pushed.
- Both images passed `bootc container lint` with 13 checks passed, one skipped,
  and one warning about runtime-directory content in `/run` and `/tmp`.
- In a disposable container from the COSMIC image, the real generator/helper
  repaired a stale GDM alias, enabled generic greetd link and selected-unit
  mask. A second run was idempotent. Native unit graph verification passed.
  The image installs only `cosmic.desktop` in its Wayland session directory.
- The three restricted supplemental Alma ARM package transactions passed in
  disposable native Alma 9/10 containers with RPM signature checks enabled.
  Alma 9 installed its matching Vulkan subpackage; Alma 10 installed Loupe and
  its loaders, plus the COSMIC greeter's fingerprint PAM dependency.
- Alma 10 ARM `cosmic-greeter-1.9.1-1.el10.aarch64` units, native configuration
  and PAM payload were compared with x64 and are byte-for-byte identical.
- The expanded 45 candidates (24 x64 / 21 ARM) passed native BlueBuild
  schema validation and Containerfile generation.
- A disposable native Fedora ARM server container built all five R580 modules
  for the base kernel `7.2.7-200.fc44.aarch64`, verified core licence and every
  vermagic, installed userspace, and passed the same checks after cleanup.
  The signed Koji fallback and kernel-preserving dependency transactions ran
  in this test. It did not load modules on the host or exercise GPU hardware.
- Alma 9 ARM fingerprint PAM installation passed in a disposable EL9 container
  with the restricted Rocky package source and signature checks. Fedora ARM
  open and Alma 9 ARM open/CUDA native dependency solves also completed.

The shared-recipe/index publisher passed
[CI at 1a1f3342](https://github.com/Pelagians/Current/actions/runs/36832190649):
all 45 native builds, five validation/matrix jobs and the publisher succeeded
(51 jobs). All 24 PR image families were published. Post-publication checks
verified 24 platform/digest/revision indexes, 45 native/debug references,
21 ARM compatibility repositories and 90 public-key signatures. Follow-up
changes require their own CI results; this records the successful baseline.

The [subsequent cleanup run](https://github.com/Pelagians/Current/actions/runs/39396476017)
built 40/45 native candidates. All five Alma 9 COSMIC candidates failed because
the upstream EL9 COPR omitted assets required by its newer desktop packages;
publication remained gated. The narrowly scoped signed noarch exception and its
retirement criteria are documented in [Alma drift](alma-drift.md).

Before release, install on a
disposable physical ARM64 UEFI machine, and perform fresh server/desktop boots.
Then perform the [persistent workstation rebase qualification](workstation-rebase-qualification.md)
on each ARM desktop pair. Record architecture, image digests, bootloader/kernel,
greeter appearance, successful login, session identity and retained preferences.
Booted workstation and GPU qualification remain pending. Container and registry
validation do not establish greeter or login behavior.
