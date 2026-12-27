#!/usr/bin/env bash
set -euo pipefail
. /usr/share/current/os-release-meta.env
[[ "$DISTRO_ID" == almalinux ]]
arch="$(uname -m)"
case "$arch" in x86_64|aarch64) ;; *) echo "Unsupported COSMIC architecture: $arch" >&2; exit 1 ;; esac
case "$EL_MAJOR" in
  9) target=epel-9 ;;
  10) target=rhel+epel-10 ;;
  *) echo "Unsupported EL major for COSMIC: $EL_MAJOR" >&2; exit 1 ;;
esac

# The greeter needs fprintd-pam, missing from Alma's ARM runtime repositories.
if [[ "$arch" == aarch64 ]]; then
  packages=(fprintd fprintd-pam)
  if [[ "$EL_MAJOR" == 9 ]]; then
    repo=current-rocky-arm-fprint
    base=https://dl.rockylinux.org/pub/rocky/9/devel/aarch64/os/
    key=https://dl.rockylinux.org/pub/rocky/RPM-GPG-KEY-Rocky-9
    packages+=(libfprint)
  else
    repo=current-alma-arm-devel
    base=https://repo.almalinux.org/almalinux/10/devel/aarch64/os/
    key=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-AlmaLinux-10
  fi
  allowed=$(IFS=,; echo "${packages[*]}")
  dnf -y --setopt=install_weak_deps=False \
    --repofrompath="${repo},${base}" \
    --setopt="${repo}.includepkgs=${allowed}" \
    --setopt="${repo}.gpgcheck=1" \
    --setopt="${repo}.gpgkey=${key}" \
    install fprintd-pam
  rpm -q "${packages[@]}"
fi

dnf -y copr enable ligenix/enterprise-cosmic "${target}-${arch}"
if [[ "$EL_MAJOR" != 9 ]]; then exit 0; fi

# EL9 provides pop-icon-theme but lacks the two signed noarch assets below.
repo=current-el9-cosmic-assets
base=https://download.copr.fedorainfracloud.org/results/ligenix/enterprise-cosmic
dnf -y --setopt=install_weak_deps=False \
  --repofrompath="${repo},${base}/rhel+epel-10-${arch}/" \
  --setopt="${repo}.includepkgs=cosmic-icon-theme,cosmic-wallpapers" \
  --setopt="${repo}.gpgcheck=1" \
  --setopt="${repo}.gpgkey=${base}/pubkey.gpg" \
  --setopt="${repo}.skip_if_unavailable=False" \
  install cosmic-icon-theme.noarch cosmic-wallpapers.noarch
for package in cosmic-icon-theme cosmic-wallpapers; do
  [[ "$(rpm -q "$package" --queryformat '%{ARCH}')" == noarch ]]
  [[ -z "$(rpm -q --scripts "$package")" ]]
  rpm -ql "$package" | while IFS= read -r path; do
    case "$path" in
      /usr/share/icons/*|/usr/share/backgrounds/cosmic|/usr/share/backgrounds/cosmic/*|/usr/share/licenses/*) ;;
      *) echo "Unexpected COSMIC asset payload: $path" >&2; exit 1 ;;
    esac
  done
done
dnf -q --disablerepo='*' repoquery --installed --whatprovides 'cosmic-icon-theme >= 1.9.0' \
  --qf '%{name}.%{arch}' | grep -Fx cosmic-icon-theme.noarch
