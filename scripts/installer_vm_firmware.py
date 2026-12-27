"""UEFI machine profiles for the disposable installer VM on Ubuntu 24.04."""


def firmware(arch, secure_boot):
    """Return a read-only code image and a template to copy once per VM."""
    if arch == 'x86_64':
        base, size = '/usr/share/OVMF/OVMF_', '_4M'
    elif arch == 'aarch64':
        base, size = '/usr/share/AAVMF/AAVMF_', ''
    else:
        raise ValueError('Unsupported UEFI architecture')
    # Ubuntu's .ms pair includes pre-enrolled keys. A Secure Boot capable
    # binary with a blank variable store would leave the VM in setup mode.
    # Use capable code even in setup mode. The no-secboot binaries can
    # omit SecureBoot entirely, which cannot establish an observed value.
    code = '.ms.fd' if secure_boot else '.secboot.fd'
    variables = '.ms.fd' if secure_boot else '.fd'
    return base + 'CODE' + size + code, base + 'VARS' + size + variables


def qemu_args(arch, secure_boot, accel, code, root, disk, iso, install):
    """Use the original ISO and preserve the guest's own EFI store on reboot."""
    if accel not in ('tcg', 'kvm') or code != firmware(arch, secure_boot)[0]:
        raise ValueError('Invalid VM acceleration or firmware profile')
    arm = arch == 'aarch64'
    machine = 'virt,gic-version=3' if arm else 'q35'
    extra = []
    if not arm:
        machine += ',smm=on'
        extra = ['-global', 'driver=cfi.pflash01,property=secure,value=on']
    # The Ubuntu ARM runner has no nested KVM. Use a fixed single-core
    # profile there so TCG does not have to synchronize four vCPUs while
    # the installer is starting. Keep KVM and x86 profiles unchanged.
    emulate_arm = arm and accel == 'tcg'
    cpu = 'neoverse-n1' if emulate_arm else 'host' if accel == 'kvm' else 'max'
    args = ['qemu-system-' + arch, '-machine', machine + ',accel=' + accel,
            '-cpu', cpu, '-smp', '1' if emulate_arm else '4', '-m', '8192',
            *extra,
            '-drive', 'if=pflash,format=raw,readonly=on,file=' + code,
            '-drive', 'if=pflash,format=raw,file=' + str(root / 'vars.fd'),
            '-device', 'virtio-gpu-pci' if arm else 'virtio-vga', '-display', 'none',
            '-device', 'qemu-xhci', '-device', 'usb-tablet']
    if arm:
        # virt has neither a PS/2 keyboard nor a PC IDE CD drive. Keep the
        # install disk on virtio-blk (vda), distinct from the ejectable CD.
        args += ['-device', 'usb-kbd',
                 '-drive', 'if=none,id=osdisk,format=qcow2,file=' + str(disk),
                 '-device', 'virtio-blk-pci,drive=osdisk',
                 '-device', 'virtio-scsi-pci,id=scsi0']
        if install:
            # AAVMF reselects the SCSI CD despite Kickstart reboot --eject.
            # Exit on the installer reset so the next start can omit the CD.
            args += ['-no-reboot', '-drive', 'if=none,id=media,media=cdrom,format=raw,readonly=on,file=' + str(iso),
                     '-device', 'scsi-cd,bus=scsi0.0,drive=media,bootindex=1']
    else:
        args += ['-drive', 'if=virtio,format=qcow2,file=' + str(disk)]
        if install:
            args += ['-cdrom', str(iso), '-boot', 'order=d']
        else:
            args += ['-boot', 'order=c']
    return args
