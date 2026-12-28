#!/usr/bin/env bash
set -euxo pipefail

# The package transaction can change the kernel. Never use the builder's uname -r.
kernel=$(rpm -q kernel-core --queryformat '%{VERSION}-%{RELEASE}.%{ARCH}\n')
[[ -n "$kernel" && "$kernel" != *$'\n'* ]]
driver=$(rpm -q nvidia-driver --queryformat '%{VERSION}')
license='Dual MIT/GPL'
case "$1" in
  580)
    license=NVIDIA
    [[ "$driver" == 580.* ]]
    rpm -qa --queryformat '%{NAME}\n' | awk '
      /^kmod-nvidia-580\.[0-9]+\.[0-9]+-[0-9]/ { prebuilt = 1 }
      tolower($0) ~ /dkms/ { dkms = 1 }
      END { if (!prebuilt || dkms) { print "Expected a prebuilt NVIDIA 580 kmod without DKMS" > "/dev/stderr"; exit 1 } }'
    ;;
  580-akmod) license=NVIDIA; [[ "$driver" == 580.* ]] ;;
  open-dkms) dkms autoinstall -k "$kernel" ;;
  open|open-akmod) ;;
  *) echo "Unsupported NVIDIA module type: $1" >&2; exit 1 ;;
esac

# The akmod build already indexed the installed modules.
if [[ "$1" != *-akmod ]]; then depmod "$kernel"; fi
version=$(modinfo -k "$kernel" -F version nvidia)
[[ -n "$version" && "$version" == "$driver" ]]
[[ "$(modinfo -k "$kernel" -F license nvidia)" == "$license" ]]
# Alma's open driver can use kABI-compatible weak updates. The other builds
# install a module specifically for the image kernel.
if [[ "$1" != open ]]; then
  [[ "$(modinfo -k "$kernel" -F vermagic nvidia)" == "$kernel "* ]]
fi

# Containers supply the SDK. Check the host interfaces without requiring a GPU.
rpm -q --whatprovides /usr/bin/nvidia-smi /usr/bin/nvidia-ctk /etc/OpenCL/vendors/nvidia.icd \
  'libcuda.so.1()(64bit)' 'libnvidia-ml.so.1()(64bit)' 'libnvidia-opencl.so.1()(64bit)' 'libOpenCL.so.1()(64bit)'
