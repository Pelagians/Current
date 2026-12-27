#!/usr/bin/bash
# Run in a disposable BlueBuild stage. Only the tested RPM leaves the builder.
set -euo pipefail
cd "$(dirname "$0")"
source /etc/os-release
case "$ID:$VERSION_ID" in
    fedora:44)
        nvr=0.3.2-1.fc44
        repo=https://mirrors.kernel.org/fedora/updates/44/Everything/source/tree/Packages/r
        sha=bf2c62b0964f12c89092e5a50ec93f9d317a3c798d0a15d0ba899f7038eb8c4f
        fixtures=7323519fb230d0508e6a9ccbd65763d735fd6af713725aead6c3f015544c48fe
        tools=(cargo-rpm-macros cargo gcc)
        ;;
    almalinux:9*|almalinux:10*)
        if [[ "$VERSION_ID" == 9* ]]; then
            nvr=0.2.35-1.el9_8
            minor=9.8
            sha=e3213cfb2dd92814d1dee047101d6e85fe9fa6b615cca0010754a3c11782781d
        else
            nvr=0.2.35-1.el10_2
            minor=10.2
            sha=8b633514427f4d4bbd2b7abbbb2a7c3e3c86b92cae90cf28304be0a0f9c8d4c7
        fi
        repo=https://repo.almalinux.org/vault/$minor/AppStream/Source/Packages
        fixtures=567cf5190f5599d068de4a196b5dccaa184b156eab0a9e0ce0cc9bb2027a44cf
        tools=(rust-toolset git)
        ;;
    *) echo "Unsupported bootupd builder $ID $VERSION_ID" >&2; exit 1 ;;
esac
version=${nvr%-*}
top=/build
dnf -y install rpm-build make patch openssl-devel systemd tar zstd "${tools[@]}"
download() {
    curl -fsSL --retry 4 -o "$2" "$1"
    printf '%s  %s\n' "$3" "$2" | sha256sum -c -
}
download "$repo/rust-bootupd-$nvr.src.rpm" /tmp/native.src.rpm "$sha"
rpm --define "_topdir $top" -i /tmp/native.src.rpm
# Native .crate archives omit the JSON fixtures needed for cfg(test).
download "https://codeload.github.com/coreos/bootupd/tar.gz/refs/tags/v$version" \
    "$top/SOURCES/fixtures.tar.gz" "$fixtures"
cp evr.patch fedora45-state.json "$top/SOURCES/"
# Upstream parse_evr recognizes only native .ARCH suffixes. Its two RPM
# parser tests hardcode .x86_64. Adapt only their test data on native ARM.
sed -i -e "s/^Release:.*/Release: ${nvr#*-}.current1/" \
    -e '/^Source1:/a Source2: fixtures.tar.gz\nSource3: fedora45-state.json\nPatch900: evr.patch' \
    -e '/^%cargo_prep/i %ifarch aarch64\nsed -i "/^mod tests {/,\$ { s/\\.x86_64/.aarch64/g; s/-x64-/-aa64-/g; }" src/packagesystem.rs\n%endif' \
    -e '/^%cargo_prep/i tar -xzf %{SOURCE2} --strip-components=1 bootupd-%{version}/tests/fixtures\ncp %{SOURCE3} tests/fixtures/' \
    -e '/^%changelog/i %check\n%cargo_test -- --bin bootupd -- model::test packagesystem::tests model_legacy::test\n' \
    "$top/SPECS/rust-bootupd.spec"
CARGO_NET_OFFLINE=true rpmbuild --define "_topdir $top" -bb "$top/SPECS/rust-bootupd.spec"
mkdir /out
cp "$top"/RPMS/*/bootupd-"$nvr.current1".*.rpm /out/
