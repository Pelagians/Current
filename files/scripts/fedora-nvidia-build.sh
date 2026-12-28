#!/usr/bin/env bash
set -euxo pipefail

install_kernel_headers() {
  kernel_version="$(rpm -q kernel --queryformat '%{VERSION}-%{RELEASE}.%{ARCH}')"
  if dnf repoquery --available --qf '%{name}' "kernel-devel-matched-${kernel_version}" | grep -qx kernel-devel-matched; then
    dnf -y --setopt=install_weak_deps=False install "kernel-devel-${kernel_version}" "kernel-devel-matched-${kernel_version}"
  else
    echo "Matching kernel-devel absent from repos; fetching signed Fedora Koji build ${kernel_version}" >&2
    kernel_ver="$(rpm -q kernel --queryformat '%{VERSION}')"
    kernel_rel="$(rpm -q kernel --queryformat '%{RELEASE}')"
    kernel_arch="$(rpm -q kernel --queryformat '%{ARCH}')"
    signer="$(rpm -q kernel --queryformat '%{RSAHEADER:pgpsig}' | sed 's/.*Key ID //')"
    [[ "$signer" =~ ^[0-9a-f]{16}$ && "$kernel_ver" =~ ^[0-9.]+$ &&
       "$kernel_rel" =~ ^[0-9A-Za-z._]+$ && "$kernel_arch" =~ ^(x86_64|aarch64)$ ]]
    header_rpms=()
    for package in kernel-devel kernel-devel-matched; do
      header_rpm="/tmp/${package}-${kernel_version}.rpm"
      curl -fLsS --retry 5 -o "$header_rpm" \
        "https://kojipkgs.fedoraproject.org/packages/kernel/${kernel_ver}/${kernel_rel}/data/signed/${signer: -8}/${kernel_arch}/${package}-${kernel_version}.rpm"
      [[ "$(rpm -qp "$header_rpm" --queryformat '%{NAME} %{VERSION}-%{RELEASE}.%{ARCH}')" == "${package} ${kernel_version}" ]]
      header_rpms+=("$header_rpm")
    done
    dnf -y --setopt=install_weak_deps=False --setopt=localpkg_gpgcheck=True install "${header_rpms[@]}"
    rm -f "${header_rpms[@]}"
  fi
  test -d "/usr/src/kernels/${kernel_version}"
  kernel_guard='kernel,kernel-core,kernel-modules*,kernel-devel,kernel-devel-matched'
  dnf -y --setopt=install_weak_deps=False --exclude="$kernel_guard" install akmods gcc-c++ kmod
}

verify_modules() {
  for module in nvidia nvidia-drm nvidia-modeset nvidia-peermem nvidia-uvm; do
    path="$(find "/usr/lib/modules/${kernel_version}/extra/nvidia" -maxdepth 1 -type f -name "${module}.ko*" -print -quit)"
    test -n "$path"
    if [[ "$module" == nvidia ]]; then
      [[ "$(modinfo -F license "$path")" == "$expected_license" ]]
    fi
    [[ "$(modinfo -F vermagic "$path")" == "${kernel_version} "* ]]
  done
}

cleanup_build_packages() {
  # Removing kernel-headers also removes glibc-devel and the core GCC package.
  dnf -y remove akmod-nvidia akmods kernel-devel
  [[ "$(rpm -q kernel-core --queryformat '%{VERSION}-%{RELEASE}.%{ARCH}')" == "$kernel_version" ]]
  verify_modules
  if [[ "${CURRENT_NVIDIA_VARIANT}" == open ]]; then
    rpm -q cuda cuda-devel cuda-nvcc
    test -x /usr/bin/nvcc
    /usr/bin/nvcc --version
    # Fedora 45 can use system GCC without a separate cuda-gcc RPM.
    # Compile without a GPU to verify the retained headers and host compiler.
    local probe
    probe="$(mktemp -d)"
    echo '__global__ void probe() {}' > "$probe/check.cu"
    /usr/bin/nvcc -c "$probe/check.cu" -o "$probe/check.o"
    test -s "$probe/check.o"
    rm -f "$probe/check.cu" "$probe/check.o"
    rmdir "$probe"
  fi
}

build_akmod() {
  mkdir -p /var/tmp
  chmod 1777 /var/tmp
  install_kernel_headers
  cp /usr/sbin/akmodsbuild /usr/sbin/akmodsbuild.backup
  sed -i '/if \[\[ -w \/var \]\] ; then/,/fi/d' /usr/sbin/akmodsbuild
  dnf -y --setopt=install_weak_deps=False --exclude="$kernel_guard" --enablerepo="$repo" \
    install akmod-nvidia nvidia-kmod-common nvidia-modprobe
  akmods --force --kernels "${kernel_version}" --kmod nvidia ||
    (cat /var/cache/akmods/nvidia/*.failed.log && exit 1)
  mv /usr/sbin/akmodsbuild.backup /usr/sbin/akmodsbuild
  verify_modules
  depmod "${kernel_version}"
  dnf -y --setopt=install_weak_deps=False --exclude="$kernel_guard" --enablerepo="$repo" \
    install nvidia-driver nvidia-persistenced nvidia-driver-cuda
  if [[ "${CURRENT_NVIDIA_VARIANT}" == open ]]; then
    dnf -y --setopt=install_weak_deps=False --exclude="$kernel_guard" --enablerepo="$repo" install cuda cuda-devel
  fi
  cleanup_build_packages
}

main() {
  local phase=${1:-} repo expected_license cuda_release=fedora44
  case "$phase" in
    driver|workstation) ;;
    *) echo "Unsupported NVIDIA build phase: $phase" >&2; exit 1 ;;
  esac
  case "${CURRENT_NVIDIA_VARIANT}:$(uname -m)" in
    580:x86_64|580:aarch64) repo=fedora-nvidia-580; expected_license=NVIDIA ;;
    open:aarch64) repo=fedora-nvidia; expected_license="Dual MIT/GPL" ;;
    open:x86_64) repo="cuda-${cuda_release}-x86_64" ;;
    *) echo 'Unsupported NVIDIA variant/architecture' >&2; exit 1 ;;
  esac

  # Negativo17 must be absent during intervening desktop transactions.
  if [[ "$repo" == fedora-* ]]; then
    curl -fLsS --retry 5 -o "/etc/yum.repos.d/${repo}.repo" "https://negativo17.org/repos/${repo}.repo"
  fi
  if [[ "$phase" == workstation ]]; then
    dnf -y --setopt=install_weak_deps=False --enablerepo="$repo" \
      install libnvidia-cfg libnvidia-fbc nvidia-libXNVCtrl nvidia-settings libva-nvidia-driver
  elif [[ "$repo" == cuda-* ]]; then
    curl -fLsS --retry 5 -o /etc/yum.repos.d/cuda.repo \
      "https://developer.download.nvidia.com/compute/cuda/repos/${cuda_release}/x86_64/cuda-${cuda_release}.repo"
    dnf config-manager setopt "${repo}.enabled=0"
    dnf -y --setopt=install_weak_deps=False --enablerepo="$repo" \
      install kmod-nvidia-open-dkms nvidia-open nvidia-driver nvidia-driver-cuda cuda-toolkit
    bash "$(dirname "${BASH_SOURCE[0]}")/verify-nvidia-module.sh" open-dkms
  else
    build_akmod
  fi
  if [[ "$repo" == fedora-* ]]; then rm -f "/etc/yum.repos.d/${repo}.repo"; fi
  if [[ "$phase" == driver ]]; then rpm -q gcc kernel-headers; fi
  ldconfig
}

if [[ "${BASH_SOURCE[0]:-}" == "$0" ]]; then main "$@"; fi
