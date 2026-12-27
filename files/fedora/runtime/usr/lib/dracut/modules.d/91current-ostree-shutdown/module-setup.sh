#!/usr/bin/bash

depends() {
    echo shutdown
}

install() {
    # Run after dracut's oldroot teardown, before 70dm removes the root LV.
    inst_hook shutdown 20 "$moddir/current-etc.sh"
}
