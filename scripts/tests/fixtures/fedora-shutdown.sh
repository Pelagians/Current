#!/bin/sh
# systemd 262 may park a busy /etc bind outside /oldroot. Dracut has
# moved that tree under /oldsys/run by the time shutdown hooks run.
while read -r _ _ _ root mp rest; do
    case "$rest" in *" - xfs "*) info "Current VM XFS: $root $mp $rest" ;; esac
    case "$mp" in
        /oldsys/run/shutdown/mounts/*) ;;
        *) continue ;;
    esac
    case "$rest" in *" - xfs "*) ;; *) continue ;; esac
    name=${mp##*/}
    [ "$mp" = "/oldsys/run/shutdown/mounts/$name" ] && [ "${#name}" -eq 16 ] || continue
    case "$name" in *[!0-9a-f]*) continue ;; esac
    deploy=${root#/ostree/deploy/default/deploy/}
    hash=${deploy%%.*}
    serial=${deploy#*.}
    serial=${serial%/etc}
    [ "$root" = "/ostree/deploy/default/deploy/$hash.$serial/etc" ] || continue
    [ "${#hash}" -eq 64 ] && [ -n "$serial" ] || continue
    case "$hash" in *[!0-9a-f]*) continue ;; esac
    case "$serial" in *[!0-9]*) continue ;; esac
    if timeout --signal=KILL 5s umount -- "$mp"; then
        info "Unmounted parked OSTree /etc at $mp."
    else
        rc=$?
        if [ "$rc" -eq 137 ] || [ "$rc" -eq 124 ]; then
            warn "Unmounting $mp timed out."
            return 0
        fi
        [ -z "${final:-}" ] || warn "Unmounting $mp failed with status $rc."
        return 1
    fi
done < /proc/self/mountinfo
return 0
