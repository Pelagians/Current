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
  open-dkms) dkms autoinstall -k "$kernel" ;;
  open) ;;
  *) echo "Unsupported NVIDIA module type: $1" >&2; exit 1 ;;
esac

depmod "$kernel"
version=$(modinfo -k "$kernel" -F version nvidia)
[[ -n "$version" && "$version" == "$driver" ]]
[[ "$(modinfo -k "$kernel" -F license nvidia)" == "$license" ]]
# Alma's open driver can use kABI-compatible weak updates. The other builds
# install a module specifically for the image kernel.
if [[ "$1" != open ]]; then
  [[ "$(modinfo -k "$kernel" -F vermagic nvidia)" == "$kernel "* ]]
fi
