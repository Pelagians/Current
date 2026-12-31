"""Exercise the ISO build wrapper with isolated container, signing and sudo mocks."""
import importlib.util
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('bootstrap_build', ROOT / 'scripts/bootstrap-build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
vm_spec = importlib.util.spec_from_file_location('installer_vm', ROOT / 'scripts/test-unified-installer-vm.py')
vm = importlib.util.module_from_spec(vm_spec)
with patch.object(sys, 'path', [str(ROOT / 'scripts'), *sys.path]):
    vm_spec.loader.exec_module(vm)
    import installer_vm_policy
policy_spec = importlib.util.spec_from_file_location('storage_policy', ROOT / 'installer/unified/storage-policy.py')
policy = importlib.util.module_from_spec(policy_spec)
policy_spec.loader.exec_module(policy)


class UnifiedISO(unittest.TestCase):
    def test_secure_boot_guest_rejects_unrelated_failures_and_pending_changes(self):
        plan = dict(hardware=dict(secure_boot='enabled', efi_vendor='fedora', architecture='aarch64'),
                    candidates=[dict(image='fedora-server')])
        blocked = dict(candidates=[], recommended=None, blocked=['Secure Boot'])
        with patch.object(installer_vm_policy, 'plan_for') as output, patch.object(subprocess, 'run') as run:
            def guest(stage):
                output.side_effect = [plan, blocked, blocked]
                installer_vm_policy.check(stage, 'aarch64')

            guest('bootstrap')
            run.assert_not_called()
            run.return_value = SimpleNamespace(returncode=1, stderr='Secure Boot', stdout='')
            guest('destination')
            self.assertEqual(run.call_count, 2)
            run.return_value.stderr = 'Finish setup first'
            with self.assertRaises(AssertionError):
                guest('destination')

        slot = dict(image={'image': 'source'}, imageDigest='sha256:' + 'a'*64)
        status = dict(booted=dict(image=slot))
        self.assertEqual(vm.policy_boot_state(dict(status=status, spec={})), vm.boot_identity(slot))
        for state, spec in ((dict(status, staged=True), {}), (dict(status, rollbackQueued=True), {}),
                            (status, dict(bootOrder='rollback'))):
            with self.assertRaises(RuntimeError):
                vm.policy_boot_state(dict(status=state, spec=spec))

    def test_grub_menu_includes_narrow_ovmf_but_excludes_boot_progress(self):
        self.assertTrue(vm.current_grub_menu('GRUB version 2.12\n *Install Current (experimental)'))
        self.assertTrue(vm.current_grub_menu('GRUB version 2.12\n *Install Curr>'))
        self.assertTrue(vm.current_grub_menu('GRUB version 2.12\nThe\n\nhighlighted entry will be executed automatically in 24s.'))
        self.assertFalse(vm.current_grub_menu('Boot ing\n “Install Current (exper inental)”'))
        self.assertFalse(vm.current_grub_menu('GRUB version 2.12\nOther boot menu'))

    def test_welcome_layout_distinguishes_actual_repaired_and_clipped_vm_frames(self):
        fixtures = ROOT / 'scripts/tests/fixtures/cosmic-welcome'
        self.assertTrue(vm.welcome_layout_review((fixtures / 'repaired-alma9.tsv').read_text()))
        with self.assertRaisesRegex(RuntimeError, 'clips or obscures'):
            vm.welcome_layout_review((fixtures / 'clipped-fedora.tsv').read_text())
        self.assertFalse(vm.welcome_layout_review(''))

    def test_health_receipts_are_allowed_at_source_and_each_reboot_stage(self):
        for stage in ('source', 'rebase-target', 'rebase-target-reboot', 'rebase-rollback'):
            self.assertTrue(vm.allowed_evidence_path('/' + stage + '-avahi-startup.log'))
            self.assertTrue(vm.allowed_evidence_path('/' + stage + '-bootloader.log'))
            self.assertTrue(vm.allowed_evidence_path('/' + stage + '-workstation-health.log'))
            self.assertTrue(vm.allowed_evidence_path('/' + stage + '-before-workstation-health.log'))
            self.assertTrue(vm.allowed_evidence_path('/' + stage + '-cosmic-shutdown.log'))
            for phase in ('before', 'after'):
                self.assertTrue(vm.allowed_evidence_path('/' + stage + '-' + phase + '-portal.png'))
        for stage in ('bootstrap', 'bootstrap-reboot', 'destination', 'destination-reboot', 'rollback', 'recovery-bootstrap', 'journal-final'):
            self.assertTrue(vm.allowed_evidence_path('/' + stage + '-avahi-startup.log'))
            self.assertTrue(vm.allowed_evidence_path('/' + stage + '-bootloader.log'))
        self.assertFalse(vm.allowed_evidence_path('/unknown-avahi-startup.log'))
        self.assertFalse(vm.allowed_evidence_path('/unknown-bootloader.log'))
        for path in ('/bootstrap-account-labels.log', '/installer-account-diagnostics.log'):
            self.assertTrue(vm.allowed_evidence_path(path))
        for path in ('/etc/shadow', '/../source-workstation-health.log',
                     '/source-workstation-health.log/../../result.json', '/result.json',
                     '/source-before-portal.png/../result.json', '/bootstrap-before-portal.png', '/source-after-portal.jpg'):
            self.assertFalse(vm.allowed_evidence_path(path))

    def test_kernel_uuid_is_canonicalized_without_accepting_echoed_or_ambiguous_identity(self):
        kernel = '34a37482-35b5-4215-a529-c75fa46fe7a8'
        echo = 'printf "COSMIC_BOOT_ID=%s" "$(cat /proc/sys/kernel/random/boot_id)"\r\n'
        native = 'COSMIC_BOOT_ID=' + kernel + '\r\n'
        self.assertEqual(vm.cosmic_boot_id(echo + native), kernel.replace('-', ''))
        self.assertEqual(vm.cosmic_boot_id(native.upper()), kernel.replace('-', ''))
        for invalid in (echo, native + native, 'COSMIC_BOOT_ID=bad\n', 'COSMIC_BOOT_ID=' + '0' * 32 + '\n'):
            with self.subTest(invalid=invalid), self.assertRaises((ValueError, RuntimeError)):
                vm.cosmic_boot_id(invalid)

    def test_completed_cosmic_boots_require_original_journal_identity_and_no_panics_or_cores(self):
        event = dict(_BOOT_ID='a' * 32, SYSLOG_IDENTIFIER='xdg-desktop-portal-cosmic',
                     MESSAGE='wayland dispatch: Broken pipe; terminating portal')
        def native(*events):
            return '\n'.join(json.dumps(event) for event in events)
        result = vm.cosmic_shutdown_summary(native(event))
        self.assertTrue(result['passed'])
        self.assertEqual(result['wayland_dispatch_errors'], 1)
        panic = dict(event, MESSAGE="thread '<unnamed>' panicked at 'wayland dispatch: Broken pipe'")
        self.assertFalse(vm.cosmic_shutdown_summary(native(event, panic))['passed'])
        keyboard = dict(event, SYSLOG_IDENTIFIER='cosmic-session',
                        MESSAGE='Cannot enable EI keyboard: native XKB library rejected EI keymap')
        result = vm.cosmic_shutdown_summary(native(keyboard))
        self.assertFalse(result['passed'])
        self.assertEqual(len(result['keyboard_errors']), 1)
        core = dict(event, SYSLOG_IDENTIFIER='systemd-coredump',
                    COREDUMP_EXE='/usr/bin/cosmic-panel', COREDUMP_SIGNAL='6')
        self.assertFalse(vm.cosmic_shutdown_summary(native(core))['passed'])
        welcome = dict(event, SYSLOG_IDENTIFIER='systemd', MESSAGE=(
            'app-com.system76.CosmicInitialSetup@autostart.service: Main process exited, code=dumped, status=11/SEGV'))
        self.assertFalse(vm.cosmic_shutdown_summary(native(welcome))['passed'])
        clean = dict(welcome, MESSAGE='app-com.system76.CosmicInitialSetup@autostart.service: Consumed 2.976s CPU time.')
        self.assertTrue(vm.cosmic_shutdown_summary(native(clean))['passed'])
        unrelated = dict(core, COREDUMP_EXE='/usr/bin/unrelated')
        self.assertTrue(vm.cosmic_shutdown_summary(native(unrelated))['passed'])
        for text in ('', '[]', native(dict(event, _BOOT_ID=None)),
                     native(event, dict(event, _BOOT_ID='b' * 32))):
            with self.subTest(text=text), self.assertRaises(RuntimeError):
                vm.cosmic_shutdown_summary(text)

    def test_welcome_worker_failure_is_distinct_from_channel_close(self):
        worker = dict(_BOOT_ID='a' * 32, _EXE='/usr/bin/cosmic-initial-setup')
        for error in ('SCTK thread failed: Calloop', 'SCTK thread panicked during unwind'):
            report = vm.cosmic_shutdown_summary(json.dumps(dict(worker, MESSAGE=list(error.encode()))))
            self.assertFalse(report['passed'])
            self.assertEqual(report['welcome_failures'][0]['message'], error)
        closed = dict(worker, MESSAGE='SCTK failed to send Control::AboutToWait. Disconnected')
        report = vm.cosmic_shutdown_summary(json.dumps(closed))
        self.assertTrue(report['passed'])
        self.assertEqual(report['welcome_disconnects'], 1)

    def test_accent_ocr_regions_exclude_headers_edges_grey_and_large_shapes(self):
        def pixel(x, y):
            if (x in (0, 399) or y in (0, 239) or
                    (50 <= x <= 110 and 10 <= y <= 41) or
                    (20 <= x <= 300 and 125 <= y <= 145) or
                    (250 <= x <= 310 and 170 <= y <= 201)):
                return (90, 210, 220)
            return (80, 80, 80)
        self.assertEqual(vm.accent_footer_regions(400, 240, pixel), [(256, 176, 305, 196)])

    def test_cosmic_onboarding_requires_unique_visible_footer_control(self):
        header = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'
        def word(text='Next', x=900, y=720, confidence=95):
            return f'5\t1\t1\t1\t1\t1\t{x}\t{y}\t60\t20\t{confidence}\t{text}\n'
        self.assertEqual(vm.visible_control(header + word(), 1280, 800), ('Next', 930, 730))
        self.assertEqual(vm.visible_control(header + word('Finish'), 1280, 800), ('Finish', 930, 730))
        network_page = word('No networks have been found', x=300, y=300)
        options = dict(labels=('skip',), required_phrase='No networks have been found')
        self.assertEqual(vm.visible_control(header + network_page + word('Skip'), 1280, 800, **options), ('Skip', 930, 730))
        self.assertIsNone(vm.visible_control(header + word('Skip'), 1280, 800, **options))
        location = word('Timezone and location', x=300, y=100) + word('Closest', x=340, y=250)
        search_options = dict(labels=('closest',), required_phrase='Timezone and location', minimum_y=0)
        self.assertEqual(vm.visible_control(header + location, 1280, 800, **search_options), ('Closest', 370, 260))
        self.assertIsNone(vm.visible_control(header + word('Closest', x=340, y=250), 1280, 800, **search_options))
        auth_options = dict(labels=('password',), required_phrase='Authentication is required to set the system timezone', minimum_y=0, control_confidence=45)
        prompt = word('Authentication is required to set the system timezone', x=450, y=330)
        field = word('Password', x=480, y=365)
        self.assertEqual(vm.visible_control(header + prompt + field, 1280, 800, **auth_options), ('Password', 510, 375))
        for invalid in (field, prompt, prompt + field + word('Password', x=500, y=400)):
            self.assertIsNone(vm.visible_control(header + invalid, 1280, 800, **auth_options))
        observed = (ROOT / 'scripts/tests/fixtures/cosmic-welcome/timezone-authentication.tsv').read_text()
        self.assertEqual(vm.visible_control(observed, 1280, 800, **auth_options), ('Password', 538, 373))
        submit_options = dict(labels=('authenticate',), required_phrase=auth_options['required_phrase'], minimum_y=0)
        self.assertEqual(vm.visible_control(observed, 1280, 800, **submit_options), ('Authenticate', 842, 462))
        observed_fedora = (ROOT / 'scripts/tests/fixtures/cosmic-welcome/timezone-authentication-fedora.tsv').read_text()
        self.assertEqual(vm.visible_control(observed_fedora, 1280, 800, **auth_options), ('Password', 538, 373))
        self.assertEqual(vm.visible_control(observed_fedora, 1280, 800, **submit_options), ('Authenticate', 842, 462))
        self.assertIsNone(vm.visible_control(header + prompt + word('Password', confidence=44), 1280, 800, **auth_options))
        focused = (ROOT / 'scripts/tests/fixtures/cosmic-welcome/timezone-authentication-focused-fedora.tsv').read_text()
        self.assertIsNone(vm.visible_control(focused, 1280, 800, **auth_options))
        self.assertEqual(vm.visible_control(focused, 1280, 800, **submit_options), ('Authenticate', 842, 462))
        self.assertEqual(vm.timezone_field_ocr_region(focused, 1280, 800), (473, 360, 573, 388))
        # Raw full-frame OCR may miss the cyan submission label. Its separate
        # crop has not run yet; that must not prevent a field re-read.
        without_submit = '\n'.join(line for line in focused.splitlines() if not line.endswith('\tAuthenticate')) + '\n'
        self.assertIsNone(vm.visible_control(without_submit, 1280, 800, **submit_options))
        self.assertEqual(vm.timezone_field_ocr_region(without_submit, 1280, 800), (473, 360, 573, 388))
        for invalid in (observed, focused.replace('timezone.', 'hostname.'),
                        focused + word('Password', x=520, y=400, confidence=32)):
            self.assertIsNone(vm.timezone_field_ocr_region(invalid, 1280, 800))
        for invalid in (word('Authenticate'), prompt, prompt + word('Authenticate') + word('Authenticate', x=1000)):
            self.assertIsNone(vm.visible_control(header + invalid, 1280, 800, **submit_options))
        for rows in (word(y=100), word(y=790), word(x=-1), word(confidence=20),
                     word('Skip'), word() + word('Finish', x=1000), ''):
            self.assertIsNone(vm.visible_control(header + rows, 1280, 800))

    def test_portal_consent_requires_the_observed_title_and_one_allow_control(self):
        header = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'
        title = '5\t1\t1\t1\t1\t1\t450\t280\t400\t25\t95\tAllow Apps to Take Screenshots?\n'
        allow = '5\t1\t2\t1\t1\t1\t835\t460\t65\t20\t95\tAllow\n'
        options = dict(labels=('allow',), required_phrase=('Allow Apps to Take Screenshots', 'Allow Applications to Take Screenshots'))
        for observed in (title, title.replace('Apps', 'Applications')):
            self.assertEqual(vm.visible_control(header + observed + allow, 1280, 800, **options), ('Allow', 867, 470))
        # Actual TSV separates words and inserts empty hierarchy rows at a wrap.
        wrapped = ''.join(f'5\t1\t1\t1\t1\t{i}\t450\t280\t50\t25\t95\t{word}\n' +
                          ('4\t1\t1\t1\t2\t0\t450\t310\t400\t25\t-1\t\n' if word == 'Take' else '')
                          for i, word in enumerate('Allow Applications to Take Screenshots?'.split(), 1))
        self.assertEqual(vm.visible_control(header + wrapped + allow, 1280, 800, **options), ('Allow', 867, 470))
        icon = '5\t1\t1\t1\t1\t9\t383\t270\t56\t44\t18\t||\n'
        wrapped_with_icon = wrapped.replace('5\t1\t1\t1\t1\t5', icon + '5\t1\t1\t1\t1\t5')
        self.assertEqual(vm.visible_control(header + wrapped_with_icon + allow, 1280, 800, **options), ('Allow', 867, 470))
        observed = (ROOT / 'scripts/tests/fixtures/cosmic-welcome/portal-consent-alma10.tsv').read_text()
        self.assertEqual(vm.visible_control(observed, 1280, 800, **options), ('Allow', 867, 483))
        self.assertIsNone(vm.visible_control(observed.replace('Screenshots?', 'Files?'), 1280, 800, **options))
        displaced = observed.replace('\t460\t301\t155\t18\t', '\t10\t301\t155\t18\t')
        self.assertNotEqual(observed, displaced)
        self.assertIsNone(vm.visible_control(displaced, 1280, 800, **options))
        for rows in (allow, title, title + allow + allow, title.replace('Screenshots', 'Files') + allow):
            self.assertIsNone(vm.visible_control(header + rows, 1280, 800, **options))

    def test_cross_distro_workstations_keep_desktop_unless_explicitly_selected(self):
        for source in ('fedora', 'alma9', 'alma10'):
            for target in ('fedora', 'alma9', 'alma10'):
                for desktop in ('gnome', 'cosmic', 'kde'):
                    selected = vm.workstation_target(source, desktop, target)
                    self.assertEqual(selected == desktop, source != target)
                    for dest in ('gnome', 'cosmic', 'kde'):
                        self.assertEqual(vm.workstation_target(source, desktop, target, dest), dest)

    def test_cosmic_read_region_requires_account_and_confident_password(self):
        account = '5\t1\t1\t1\t1\t1\t792\t256\t113\t14\t90\tcurrenttest\n'
        password = '5\t1\t1\t1\t1\t2\t758\t299\t60\t11\t58\tPassword:\n'
        tsv = 'level\n' + account
        self.assertEqual(vm.cosmic_greeter_region(tsv, 1280, 800), (746, 295, 908, 319))
        self.assertIsNone(vm.cosmic_greeter_region(tsv + account, 1280, 800))
        self.assertIsNone(vm.greeter_password_field(tsv + password, 1280, 800))
        self.assertEqual(vm.greeter_password_field(tsv + password.replace('\t58\t', '\t96\t'), 1280, 800), (788, 304))

    def test_sddm_requires_a_unique_password_field_near_the_vm_user(self):
        def word(label, x, y, confidence=95):
            return f'5\t1\t1\t1\t1\t1\t{x}\t{y}\t90\t20\t{confidence}\t{label}\n'
        header = 'level\n'
        user = word('currenttest', 590, 380)
        field = word('Password', 520, 455)
        self.assertEqual(vm.greeter_password_field(header + user + field, 1280, 800), (565, 465))
        for words in (user, field, user + user + field, user + field + field, user + word('Password', 520, 340),
                      user + word('Password', 1120, 455), user + word('Password', 520, 455, 45),
                      word('other', 590, 380) + field):
            self.assertIsNone(vm.greeter_password_field(header + words, 1280, 800))

    def test_rebase_allows_distinct_signed_revisions_within_one_vendor(self):
        options = dict(image_revision='a' * 40, target_revision=None, scenario='rebase-flow',
                       distribution='fedora', target_distribution='alma9', channel='br-main', target_channel=None)
        def revision(**kwargs):
            return vm.rebase_revision(SimpleNamespace(**(options | kwargs)))

        self.assertEqual(revision(), 'a' * 40)
        self.assertIsNone(revision(scenario='server-flow'))
        pair = dict(target_distribution='fedora', target_channel='br-previous', target_revision='b' * 40)
        self.assertEqual(revision(**pair), 'b' * 40)
        for bad in (dict(target_revision=None), dict(target_revision='a' * 40), dict(target_revision='b' * 39),
                    dict(target_channel=None), dict(target_channel='br-main'), dict(target_distribution=None),
                    dict(scenario='server-flow'), dict(image_revision='')):
            with self.subTest(bad), self.assertRaises(ValueError):
                revision(**(pair | bad))

    def test_vm_rebase_receipt_ignores_echoed_program_and_requires_completion(self):
        echo = "> print('REBASE_STAGED='+json.dumps({'target':target}), flush=True)\r\n"
        receipt = {'target': 'ghcr.io/pelagians/alma9-server@sha256:' + 'a' * 64,
                   'digest': 'sha256:' + 'a' * 64, 'revision': 'b' * 40}
        marker = 'REBASE_STAGED=' + json.dumps(receipt) + '\r\n'
        with self.assertRaisesRegex(RuntimeError, 'distinct image'):
            vm.staged_rebase(marker, 'alma9-server', 'b' * 40, receipt['digest'])
        self.assertEqual(vm.staged_rebase(echo + '\x1b]0;terminal\x07' + marker, 'alma9-server', 'b' * 40), receipt)
        for output in (echo, marker + marker, 'REBASE_RESOLVED=' + json.dumps(receipt)):
            with self.assertRaises(RuntimeError):
                vm.staged_rebase(output, 'alma9-server', 'b' * 40)
        for image, revision in (('alma9-kde', 'b' * 40), ('alma9-server', 'a' * 40)):
            with self.assertRaisesRegex(RuntimeError, 'requested image'):
                vm.staged_rebase(marker, image, revision)
        with self.assertRaisesRegex(RuntimeError, 'requested image'):
            vm.staged_rebase(marker.replace('a' * 64, 'c' * 64, 1), 'alma9-server', 'b' * 40)

    def test_authenticated_serial_shell_prompt_formats(self):
        for prompt in ('[currenttest@current-vm ~]$ ', 'currenttest@current-vm:~$ ',
                       '\x1b[32mcurrenttest@current-vm\x1b[0m:\x1b[32m~\x1b[0m$ '):
            self.assertRegex(prompt, vm.SHELL_PROMPT)
        for prompt in ('current-vm login: currenttest', 'root@current-vm:~# ',
                       'currenttest@current-vm:~', 'currenttest@other:~$ ', 'Password: '):
            self.assertNotRegex(prompt, vm.SHELL_PROMPT)

    def test_signed_registry_return_may_reuse_retained_embedded_manifest(self):
        native = 'sha256:' + 'a' * 64
        local = 'sha256:' + 'b' * 64
        pinned = 'ghcr.io/pelagians/current-bootstrap-x86_64@' + native
        slot = {'image': {'image': pinned}, 'imageDigest': local}
        self.assertEqual(vm.recovery_identities(slot, pinned), {(pinned, local), (pinned, native)})
        with self.assertRaises(RuntimeError):
            vm.recovery_identities(slot, pinned.replace('x86_64', 'aarch64'))

    def test_vm_rollback_identifies_repository_and_native_digest(self):
        digest = 'sha256:' + 'a' * 64
        ref = 'ghcr.io/pelagians/fedora-kde@' + digest
        slot = {'image': {'image': ref}, 'imageDigest': digest}
        self.assertEqual(vm.boot_identity(slot), (ref, digest))
        other = dict(slot, image={'image': ref.replace('fedora-kde', 'alma9-kde')})
        self.assertNotEqual(vm.boot_identity(slot), vm.boot_identity(other))
        for invalid in (dict(slot, image={}), dict(slot, imageDigest='sha256:abc')):
            with self.assertRaises(RuntimeError):
                vm.boot_identity(invalid)

    def test_vm_bootc_response_requires_a_real_native_digest(self):
        document = {'apiVersion': 'org.containers.bootc/v1', 'status': {'booted': {
            'image': {'imageDigest': 'sha256:' + 'a' * 64}}}}
        self.assertEqual(vm.bootc_document('\x1b]0;terminal\x07noise\n' + json.dumps(document)), document)
        for output in ('unrelated output', '{"apiVersion":"org.containers.bootc/v1","status":{}}'):
            with self.assertRaises(RuntimeError):
                vm.bootc_document(output)

    def test_breeze_ocr_requires_a_unique_visible_entry(self):
        def screen(tops, end=747):
            return SimpleNamespace(size=(1280, 800), getpixel=lambda p: 255
                                   if any(y <= p[1] < y + 28 and 498 <= p[0] < end for y in tops) else 0)
        self.assertEqual(vm.sddm_ocr_regions(screen([462])), [(498, 392, 747, 448), (502, 464, 745, 488)])
        self.assertFalse(vm.sddm_ocr_regions(screen([])))
        self.assertFalse(vm.sddm_ocr_regions(screen([462, 570])))
        self.assertFalse(vm.sddm_ocr_regions(screen([462], 1280)))

    def test_greeter_wake_only_moves_the_tablet(self):
        qmp = vm.QMP.__new__(vm.QMP)
        qmp.call = Mock()
        qmp.wake_greeter()
        self.assertEqual(qmp.call.call_count, 2)
        for invocation in qmp.call.call_args_list:
            self.assertEqual(invocation.args, ('input-send-event',))
            self.assertEqual([e['type'] for e in invocation.kwargs['events']], ['abs', 'abs'])

    def test_vm_absolute_pointer_stays_inside_screenshot(self):
        calls = []
        qmp = vm.QMP.__new__(vm.QMP)
        qmp.call = lambda *args, **kwargs: calls.append((args, kwargs))
        qmp.click(640, 400, 1280, 800)
        self.assertEqual(calls[0][1]['events'][0]['data'], {'axis': 'x', 'value': 16384})
        self.assertEqual(calls[0][1]['events'][1]['data'], {'axis': 'y', 'value': 16384})
        for point in ((-1, 0), (1280, 0), (0, 800)):
            with self.assertRaises(ValueError):
                qmp.click(*point, 1280, 800)

    def test_vm_status_accepts_audit_after_status_without_accepting_echo(self):
        for suffix in ('\r\n', '[   25.26] audit: session closed\r\n'):
            self.assertEqual(re.search(vm.COMMAND_RC, '\r\nVM_RC=0' + suffix)[1], '0')
            self.assertNotEqual(re.search(vm.COMMAND_RC, '\r\nVM_RC=127' + suffix)[1], '0')
        self.assertIsNone(re.search(vm.COMMAND_RC, "printf '\\nVM_RC=%s\\n' \"$?\"\r\n"))
        audit = '[   53.041425] audit: type=1104 session closed\r\n'
        for offset in range(1, len('VM_RC=') + 1):
            for status in ('0', '127'):
                marker = 'VM_RC=' + status
                split = '\r\n' + marker[:offset] + audit + marker[offset:] + '\r\n'
                self.assertEqual(re.search(vm.COMMAND_RC, split)[1], status)
        for inserted in ('unrelated\r\n', '[53.04] audit: truncated', '[53.04] other: message\r\n'):
            self.assertIsNone(re.search(vm.COMMAND_RC, '\r\nVM' + inserted + '_RC=0\r\n'))

    def test_vm_console_login_recovers_only_before_password(self):
        serial = SimpleNamespace(sendline=Mock(),
                                 expect=Mock(side_effect=[1, 0]))
        vm.console_password(serial)
        self.assertEqual(serial.sendline.call_args_list, [call('currenttest')] * 2)
        serial.expect.side_effect = [1, 1, 1]
        with self.assertRaisesRegex(RuntimeError, 'repeatedly reset'):
            vm.console_password(serial)

    def test_vm_graphical_status_ignores_serial_echo(self):
        echo = "printf 'SESSION_RESULT=%s\\n' ...\r\n"
        self.assertIsNone(vm.graphical_result(echo + 'SESSION_RESULT=pending\r\n'))
        self.assertEqual(vm.graphical_result(echo + 'SESSION_RESULT=0\r\n'), 0)
        self.assertEqual(vm.graphical_result('SESSION_RESULT=42\n'), 42)
        for output in (echo, 'SESSION_RESULT=0\nSESSION_RESULT=1\n'):
            with self.assertRaises(RuntimeError):
                vm.graphical_result(output)

    def test_vm_graphical_probe_preserves_qualifier_failure(self):
        home = self.root / 'home'
        (home / '.local/bin').mkdir(parents=True)
        (home / 'current-vm-stage').write_text('source')
        mock = home / 'mock-bin'
        mock.mkdir()
        for name in ('loginctl', 'systemctl', 'ps'):
            tool = mock / name
            tool.write_text('#!/bin/sh\nexit 0\n')
            tool.chmod(0o755)
        (home / '.local/bin/current-vm-qualify-workstation').write_text('exit 42\n')
        result = subprocess.run(['bash'], input=vm.session_probe(), text=True,
                                env=dict(os.environ, PATH=str(mock) + ':' + os.environ['PATH'], HOME=str(home), XDG_SESSION_TYPE='wayland',
                                         WAYLAND_DISPLAY='fixture', XDG_CURRENT_DESKTOP='fixture'))
        self.assertEqual(result.returncode, 42)
        self.assertEqual((home / 'current-vm-session-source.rc').read_text().strip(), '42')
        self.assertIn('DESKTOP=fixture', (home / 'current-vm-session-source.log').read_text())

    def test_journal_verifier_defers_only_unsupported_archives(self):
        root = '/var/log/journal/' + 'a' * 32 + '/'
        archive = root + 'system@000123-abcdef.journal~'
        good = 'PASS: ' + root + 'system.journal\r\n'
        unsupported = 'FAIL: ' + archive + ' (Operation not supported)\r\n'
        result = vm.journal_verification(good + unsupported + 'VERIFY_RC=1\r\n', True)
        self.assertEqual(result['deferred'], [archive])
        rotated = unsupported.replace('.journal~', '.journal')
        self.assertEqual(vm.journal_verification(good + rotated + 'VERIFY_RC=1\n', True)['deferred'], [archive[:-1]])
        with self.assertRaises(RuntimeError):
            vm.journal_verification(good + unsupported + 'VERIFY_RC=1\n')
        for bad in (unsupported.replace('Operation not supported', 'Bad message'),
                    rotated.replace('Operation not supported', 'Bad message'),
                    unsupported.replace('@000123-abcdef.journal~', '.journal'),
                    unsupported.replace('/var/log/journal/', '/tmp/')):
            with self.assertRaises(RuntimeError):
                vm.journal_verification(good + bad + 'VERIFY_RC=1\n', True)
        rollback = vm.journal_verification(good + 'PASS: ' + archive + '\nVERIFY_RC=0\n')
        self.assertTrue(set(result['deferred']).issubset(rollback['passed']))
        missing = vm.journal_verification(good + 'VERIFY_RC=0\n')
        self.assertFalse(set(result['deferred']).issubset(missing['passed']))
        for incomplete in (good, 'VERIFY_RC=0\n', good + 'VERIFY_RC=1\n',
                           good + unsupported + 'VERIFY_RC=0\n'):
            with self.assertRaises(RuntimeError):
                vm.journal_verification(incomplete, True)

    def test_vm_shutdown_acceptance_requires_pivots_and_no_final_failure(self):
        # A busy device on an initial unmount pass is allowed when the shutdown
        # initramfs subsequently takes over. Giving up before reboot is not.
        clean = 'systemd-shutdown[1]: Could not detach DM /dev/dm-0: Device or resource busy\nSuccessfully changed into root pivot.\nReturning to initrd...\ndracut: Unmounted /oldroot.\n'
        self.assertTrue(vm.shutdown_summary(clean * 2, 2)['passed'])
        self.assertTrue(vm.shutdown_summary(clean + clean.replace('Returning to initrd', 'Entering exitrd'), 2)['passed'])
        self.assertFalse(vm.shutdown_summary(clean, 2)['passed'])
        missing = clean.replace('dracut: Unmounted /oldroot.\n', '')
        self.assertFalse(vm.shutdown_summary(missing + clean, 2)['passed'])
        duplicate = clean.replace('dracut: Unmounted /oldroot.', 'dracut Warning: Unmounted /oldroot.\ndracut Warning: Unmounted /oldroot.')
        self.assertEqual(vm.shutdown_summary(duplicate, 1)['oldroot_unmounts'], 1)
        self.assertFalse(vm.shutdown_summary(missing + duplicate, 2)['passed'])
        self.assertFalse(vm.shutdown_summary(clean + 'systemd-shutdown[1]: Failed to execute shutdown binary: Permission denied\n', 1)['passed'])
        for failure in ('dracut Warning: Cannot umount /oldroot',
                        'dracut Warning: Unmounting /oldroot/sysroot timed out.',
                        'dracut Warning: reboot failed!',
                        'device-mapper: remove ioctl on current-root failed: Device or resource busy'):
            self.assertFalse(vm.shutdown_summary(clean + failure + '\n', 1)['passed'])
        for verb in ('Failed', 'Unable'):
            bad = clean * 2 + 'systemd-shutdown[1]: ' + verb + ' to finalize loop devices, DM devices, ignoring.\n'
            result = vm.shutdown_summary(bad, 2)
            self.assertFalse(result['passed'])
            self.assertEqual(len(result['finalization_failures']), 1)

    def test_vm_marker_comparison_ignores_terminal_framing(self):
        # Captured Fedora shell framing preceded a real journal entry and made
        # the first diagnostic run misreport a lost bootstrap marker.
        for terminator in ('\x07', '\x1b\\'):
            output = '\x1b]3008;start=fixture;type=command' + terminator + 'bootstrap\r\n'
            output += '\x1b[32mdestination\x1b[0m\r\n'
            self.assertEqual(vm.terminal_text(output).splitlines(), ['bootstrap', 'destination'])
        self.assertNotIn('bootstrap', vm.terminal_text('\x1b]0;bootstrap\x07destination\n').splitlines())

    def test_xfs_formatter_applies_profile_without_changing_other_formats(self):
        source = self.root / 'fsmkfs.py'
        original = '''from types import SimpleNamespace
availability = SimpleNamespace(BLOCKDEV_XFS_MKFS=True)
class FSBlockDevMkfs:
    def do_task(self, **kwargs): return kwargs
class XFSMkfs(FSBlockDevMkfs):
    ext = availability.BLOCKDEV_XFS_MKFS
    fstype = "xfs"
    can_nodiscard = True
    can_set_uuid = True
    can_label = True
    force = True
'''
        source.write_text(original)
        policy.install_xfs(source)
        namespace = {}
        exec(compile(source.read_text(), str(source), 'exec'), namespace)
        formatter = namespace['XFSMkfs']()
        options = ['-mreflink=1']
        self.assertEqual(formatter.do_task(options=options, label=True, set_uuid=True, nodiscard=True),
                         dict(options=['-mreflink=1', '-nparent=0', '-iexchange=0'], label=True, set_uuid=True, nodiscard=True))
        self.assertEqual(options, ['-mreflink=1'])
        self.assertEqual(formatter.do_task()['options'], ['-nparent=0', '-iexchange=0'])
        self.assertEqual(namespace['FSBlockDevMkfs']().do_task(), {})
        subclass = type('Subclass', (namespace['XFSMkfs'],), {})
        self.assertEqual(subclass().do_task()['options'], ['-nparent=0', '-iexchange=0'])
        for changed in (source.read_text(), original + '    def do_task(self): pass\n',
                        original.replace('force = True', 'force = False')):
            source.write_text(changed)
            with self.assertRaisesRegex(ValueError, 'contract changed'):
                policy.install_xfs(source)

    def test_vm_qmp_named_device_arguments(self):
        writes = []
        qmp = vm.QMP.__new__(vm.QMP)
        qmp.stream = SimpleNamespace(write=writes.append, readline=lambda: b'{"return": {}}\n')
        for up in (False, True):
            qmp.call('set_link', name='nic0', up=up)
            self.assertEqual(json.loads(writes[-1]), {'execute': 'set_link', 'arguments': {'name': 'nic0', 'up': up}})

    def test_installer_rejects_btrfs_mounts_and_new_formats(self):
        def device(fstype, mountpoint, exists=True, formatted=True):
            return SimpleNamespace(name='fixture', exists=exists,
                                   format=SimpleNamespace(type=fstype, mountpoint=mountpoint, exists=formatted))
        for mountpoint in ('/', '/home', '/var', '/boot', '/srv'):
            errors = []
            policy.verify_current_filesystems(SimpleNamespace(devices=[device('btrfs', mountpoint)]), {}, errors.append, None)
            self.assertEqual(len(errors), 1)
            self.assertIn('AlmaLinux', errors[0])
        for exists, formatted in ((False, False), (True, False)):
            errors = []
            policy.verify_current_filesystems(SimpleNamespace(devices=[device('btrfs', None, exists, formatted)]), {}, errors.append, None)
            self.assertEqual(len(errors), 1)
        errors = []
        policy.verify_current_filesystems(SimpleNamespace(devices=[device('xfs', '/'), device('efi', '/boot/efi'),
                                          device('btrfs', None)]), {}, errors.append, None)
        self.assertEqual(errors, [])

    def test_installer_storage_check_registration_and_upstream_drift(self):
        source = self.root / 'checker.py'
        source.write_text('def verify_root(*args): pass\nclass StorageChecker:\n'
                          '    def __init__(self):\n        self.checks = []\n'
                          '    def add_check(self, check): self.checks.append(check)\n'
                          '    def set_default_checks(self):\n        self.add_check(verify_root)\n')
        policy.install(source)
        namespace = {}
        exec(compile(source.read_text(), str(source), 'exec'), namespace)
        checker = namespace['StorageChecker']()
        checker.set_default_checks()
        self.assertEqual([check.__name__ for check in checker.checks], ['verify_root', 'verify_current_filesystems'])
        with self.assertRaisesRegex(ValueError, 'contract changed'):
            policy.install(source)
        source.write_text('class DifferentChecker: pass\n')
        with self.assertRaisesRegex(ValueError, 'contract changed'):
            policy.install(source)

    def test_vm_receipt_binding_and_checksum(self):
        iso = self.root / 'current-installer-x86_64.iso'
        iso.write_bytes(b'fixture ISO')
        digest = hashlib.sha256(iso.read_bytes()).hexdigest()
        iso.with_suffix('.iso.sha256').write_text(digest + '  ' + iso.name + '\n')
        receipt = self.root / 'build-inputs.txt'
        receipt.write_text('revision=' + 'a' * 40 + '\narchitecture=x86_64\npayload=' +
                           self.env['CURRENT_INSTALLER_PAYLOAD_REF'] + '\nembedded_source=' +
                           'localhost/current-bootstrap-payload:sha256-' + 'a' * 64 + '\n')
        self.assertEqual(vm.inputs(self.root, 'a' * 40)[1], digest)
        with self.assertRaisesRegex(ValueError, 'revision'):
            vm.inputs(self.root, 'b' * 40)
        iso.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            vm.inputs(self.root, 'a' * 40)

    def test_arm_vm_binds_receipt_and_installer_console(self):
        iso = self.root / 'current-installer-aarch64.iso'
        iso.write_bytes(b'arm ISO')
        digest = hashlib.sha256(iso.read_bytes()).hexdigest()
        iso.with_suffix('.iso.sha256').write_text(digest + '  ' + iso.name + '\n')
        receipt = self.root / 'build-inputs.txt'
        receipt.write_text('revision=' + 'a'*40 + '\narchitecture=aarch64\npayload=' +
                           self.env['CURRENT_INSTALLER_PAYLOAD_REF'] + '\nembedded_source=' +
                           'localhost/current-bootstrap-payload:sha256-' + 'a'*64 + '\n')
        with self.assertRaisesRegex(ValueError, 'payload'):
            vm.inputs(self.root, 'a'*40, 'aarch64')
        receipt.write_text(receipt.read_text().replace('bootstrap-x86_64', 'bootstrap-aarch64'))
        _, _, inputs = vm.inputs(self.root, 'a'*40, 'aarch64')
        ks = vm.kickstart(inputs, 'ephemeral', 8080, secure_boot=True)
        self.assertIn('console=ttyAMA0,115200n8', ks)
        self.assertIn('current-vm-attest.py aarch64 on', ks)
        observer = ks.split('%pre\n', 1)[1].split('%end', 1)[0]
        subprocess.run(['bash', '-n'], input=observer, text=True, check=True)
        self.assertIn('/tmp/anaconda.log', observer)
        self.assertNotIn('/dev/', observer.replace('/dev/null', ''))
        self.assertNotIn('ttyS0', ks)
        for path in ('/installer-firmware.log', '/rebase-rollback-firmware.log'):
            self.assertTrue(vm.allowed_evidence_path(path))
        self.assertFalse(vm.allowed_evidence_path('/other-firmware.log'))

    def test_device_timeout_is_only_extended_on_emulated_arm(self):
        for arch in ('aarch64', 'x86_64'):
            inputs = {'architecture': arch, 'payload': 'pinned', 'embedded_source': 'bound'}
            for accel in ('tcg', 'kvm'):
                ks = vm.kickstart(inputs, 'ephemeral', 8080, accel=accel)
                self.assertEqual('systemd.default_device_timeout_sec=180s' in ks,
                                 arch == 'aarch64' and accel == 'tcg')
                self.assertNotIn('nofail', ks)
                self.assertIn('selinux --enforcing', ks)

    def test_arm_emulation_keeps_shutdown_override_volatile_and_queues_rollback_once(self):
        for arch in ('aarch64', 'x86_64'):
            for accel in ('tcg', 'kvm'):
                command = Mock()
                vm.prepare_shutdown(command, arch, accel)
                slow = (arch, accel) == ('aarch64', 'tcg')
                if slow:
                    command.assert_called_once()
                    script = command.call_args.args[0]
                    self.assertIn('/run/systemd/system/dracut-shutdown.service.d/', script)
                    self.assertIn('TimeoutStopSec=4min', script)
                    self.assertIn('systemctl daemon-reload', script)
                    self.assertIn('TimeoutStopUSec', script)
                    self.assertNotIn('/etc/', script)
                    subprocess.run(['bash', '-n', '-c', script], check=True)
                else:
                    command.assert_not_called()
                command = Mock(side_effect=TimeoutError)
                with self.assertRaises(TimeoutError):
                    vm.queue_rollback(command, arch, accel)
                command.assert_called_once_with('sudo bootc rollback', timeout=900 if slow else 120)

    def test_vm_kickstart_only_targets_new_virtual_disk(self):
        ks = vm.kickstart({'payload': 'pinned', 'embedded_source': 'bound'}, 'ephemeral', 8080)
        self.assertIn('ignoredisk --only-use=vda', ks)
        self.assertIn('clearpart --all --initlabel --drives=vda', ks)
        self.assertIn('rootpw --lock', ks)
        self.assertIn('autopart\n', ks)
        self.assertNotIn('--fstype=', ks)
        self.assertNotIn('--nohome', ks)  # Exercise the shipping Anaconda layout.
        self.assertNotIn('NOPASSWD', ks)
        self.assertNotIn('autologin', ks)
        rejected = vm.kickstart({'payload': 'pinned', 'embedded_source': 'bound'}, 'ephemeral', 8080, 'reject-btrfs')
        self.assertIn('autopart --type=btrfs\n', rejected)
        self.assertNotIn('--fstype=xfs', rejected)

    def test_vm_negative_observer_collects_actual_validation_without_storage_commands(self):
        ks = vm.kickstart({'payload': 'pinned', 'embedded_source': 'bound'}, 'ephemeral', 8080, 'reject-btrfs')
        observer = ks.split('%pre\n', 1)[1].split('%end', 1)[0]
        # Run the real shell observer synchronously against isolated log fixtures.
        observer = observer.replace('/tmp/', str(self.root) + '/').replace('nohup sh -c', 'sh -c').replace('2>&1 &', '2>&1')
        (self.root / 'storage.log').write_text('DEBUG:anaconda.modules.storage.partitioning.validate:Found sanity error: Current cannot install using Btrfs: fixture\n')
        (self.root / 'anaconda.log').write_text('fixture summary\n')
        capture = self.root / 'uploads'
        curl = self.bin / 'curl'
        curl.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CAPTURE"\n')
        curl.chmod(0o755)
        subprocess.run(['sh', '-c', observer], check=True, timeout=5,
                       env={**os.environ, 'PATH': str(self.bin) + ':' + os.environ['PATH'], 'CAPTURE': str(capture)})
        uploads = capture.read_text().splitlines()
        self.assertEqual(len(uploads), 3)
        self.assertIn('/storage.log', uploads[1])
        self.assertIn('validation-rejected http://10.0.2.2:8080/storage-rejected.log', uploads[2])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.output = self.root / 'output'
        self.log = self.root / 'commands'
        self.env = dict(os.environ, PATH=str(self.bin) + ':' + os.environ['PATH'],
                        CURRENT_INSTALLER_PAYLOAD_REF='ghcr.io/pelagians/current-bootstrap-x86_64@sha256:' + 'a' * 64,
                        CURRENT_INSTALLER_ARCH='x86_64', CURRENT_INSTALLER_OUTPUT_DIR=str(self.output),
                        MOCK_LOG=str(self.log))
        for name, script in {
            'uname': 'echo "${MOCK_ARCH:-x86_64}"',
            'sudo': 'if [[ "$1" != chown ]]; then exec "$@"; fi',
            'cosign': 'echo "$*" >> "$MOCK_LOG"; [[ "${MOCK_VERIFY_FAIL:-0}" = 0 ]]',
            'podman': '''printf '%s\\n' "$*" >> "$MOCK_LOG"
if [[ "$1 $2" == 'image inspect' ]]; then
  case "$4" in
    *Architecture*) echo "${MOCK_OCI_ARCH:-amd64}" ;;
    *Labels*) echo 1 ;;
    *) echo sha256:runtime ;;
  esac
elif [[ "$1" == run ]]; then
  [[ "${MOCK_BUILD_FAIL:-0}" = 0 ]] || exit 1
  mkdir -p "$CURRENT_INSTALLER_OUTPUT_DIR/bootiso"
  printf 'fixture ISO' > "$CURRENT_INSTALLER_OUTPUT_DIR/bootiso/install.iso"
fi''',
        }.items():
            path = self.bin / name
            path.write_text('#!/bin/bash\nset -eu\n' + script + '\n')
            path.chmod(0o755)

    def run_build(self):
        return subprocess.run(['bash', str(ROOT / 'scripts/build-unified-installer-iso.sh')],
                              env=self.env, capture_output=True, text=True)

    def test_installer_defaults_match_pinned_bootstrap_index(self):
        recipe = (ROOT / 'recipes/bootstrap.yml').read_text()
        image, version = re.search(r'^base-image: (\S+)\nimage-version: (\S+)$', recipe, re.M).groups()
        base = f'{image}:{version}'
        self.assertRegex(base, r'^quay\.io/fedora/fedora-bootc:44@sha256:[a-f0-9]{64}$')
        runtime = (ROOT / 'installer/unified/Containerfile').read_text()
        self.assertIn(f'ARG CURRENT_INSTALLER_BASE={base}\n', runtime)
        self.env.pop('CURRENT_INSTALLER_BASE', None)
        result = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f'installer_base={base}\n', (self.output / 'build-inputs.txt').read_text())
        self.assertIn(f'--build-arg CURRENT_INSTALLER_BASE={base} ', self.log.read_text())

    def test_native_both_architectures_output_and_checksum(self):
        for arch, oci in [('x86_64', 'amd64'), ('aarch64', 'arm64')]:
            with self.subTest(arch=arch):
                output = self.root / arch
                self.env.update(CURRENT_INSTALLER_ARCH=arch, MOCK_ARCH=arch, MOCK_OCI_ARCH=oci,
                                CURRENT_INSTALLER_OUTPUT_DIR=str(output))
                result = self.run_build()
                self.assertEqual(result.returncode, 0, result.stderr)
                iso = output / f'current-installer-{arch}.iso'
                self.assertTrue(iso.exists())
                check = subprocess.run(['sha256sum', '-c', iso.name + '.sha256'], cwd=output,
                                       capture_output=True, text=True)
                self.assertEqual(check.returncode, 0, check.stderr)
                commands = self.log.read_text()
                self.assertIn('--bootc-default-fs xfs', commands)
                self.assertIn('bootc-generic-iso', commands)
                local_source = 'localhost/current-bootstrap-payload:sha256-' + 'a' * 64
                self.assertIn('--bootc-installer-payload-ref ' + local_source, commands)
                self.assertIn('tag ' + self.env['CURRENT_INSTALLER_PAYLOAD_REF'] + ' ' + local_source, commands)
                self.assertIn('--build-arg CURRENT_PAYLOAD_REF=' + self.env['CURRENT_INSTALLER_PAYLOAD_REF'], commands)
                self.assertIn('--build-arg CURRENT_PAYLOAD_SOURCE=' + local_source, commands)
                self.assertIn('--seed 42', commands)
                self.assertLess(commands.index('verify --key'), commands.index('pull --arch'))
                again = self.run_build()
                self.assertNotEqual(again.returncode, 0)
                self.assertIn('empty output directory', again.stderr)

    def test_wrong_architecture_or_unpinned_payload_fails_before_commands(self):
        for overrides in ({'CURRENT_INSTALLER_ARCH': 'aarch64'},
                          {'CURRENT_INSTALLER_PAYLOAD_REF': 'ghcr.io/pelagians/current-bootstrap:latest'},
                          {'CURRENT_IMAGE_BUILDER': 'ghcr.io/osbuild/image-builder-cli:latest'}):
            with self.subTest(overrides=overrides), patch.dict(self.env, overrides):
                self.assertNotEqual(self.run_build().returncode, 0)
                self.assertFalse(self.log.exists())

    def test_verification_and_build_errors_do_not_publish_iso(self):
        for key in ('MOCK_VERIFY_FAIL', 'MOCK_BUILD_FAIL'):
            self.env.update({key: '1', 'CURRENT_INSTALLER_OUTPUT_DIR': str(self.root / key)})
            self.assertNotEqual(self.run_build().returncode, 0)
            self.assertFalse(list((self.root / key).glob('*.iso.sha256')))
            self.env.pop(key)

    def test_bootstrap_recipe_identity(self):
        with patch.object(build, 'ROOT', self.root), patch.dict(os.environ,
                GITHUB_SHA='a' * 40, GITHUB_RUN_ID='123', GITHUB_RUN_ATTEMPT='1'):
            (self.root / 'recipes').mkdir()
            (self.root / 'recipes/bootstrap.yml').write_text((ROOT / 'recipes/bootstrap.yml').read_text())
            for arch in build.ARCHES:
                relative = build.prepare(arch)
                text = (self.root / 'recipes' / relative.lstrip('/')).read_text()
                self.assertIn('name: current-bootstrap-' + arch, text)
                self.assertIn('org.opencontainers.image.revision: "' + 'a' * 40 + '"', text)
                self.assertIn('io.current.build: "run-123-1-', text)

    def test_bootstrap_resolution_rejects_wrong_commit(self):
        raw = json.dumps({'schemaVersion': 2})
        config = {'architecture': 'amd64', 'os': 'linux', 'config': {'Labels': {
            'containers.bootc': '1', 'org.opencontainers.image.revision': 'b' * 40,
            'io.current.build': 'run-123-1-amd64'}}}
        def run(*args):
            if args[1] == 'list-tags':
                return json.dumps({'Tags': ['run-123-1-amd64-44']})
            return json.dumps(config) if '--config' in args else raw
        with patch.dict(os.environ, GITHUB_SHA='a' * 40, GITHUB_RUN_ID='123', GITHUB_RUN_ATTEMPT='1'), patch.object(build, 'run', run):
            with self.assertRaises(ValueError):
                build.resolve('x86_64')
            config['config']['Labels']['org.opencontainers.image.revision'] = 'a' * 40
            self.assertIn('@sha256:', build.resolve('x86_64'))

    def test_payload_is_not_the_installer_runtime(self):
        recipe = (ROOT / 'recipes/bootstrap.yml').read_text()
        for unwanted in ('layers/shared/core-base.yml', 'layers/shared/core.yml', 'anaconda', 'cosmic', 'gnome', 'k3s', 'ceph'):
            self.assertNotIn(unwanted, recipe)
        containerfile = (ROOT / 'installer/unified/Containerfile').read_text()
        self.assertIn('FROM ${CURRENT_INSTALLER_BASE}', containerfile)
        self.assertIn('grub2-efi-aa64-cdboot shim-aa64', containerfile)
        kickstart = (ROOT / 'installer/unified/interactive-defaults.ks').read_text()
        for forbidden in ('clearpart', 'autopart', 'zerombr', 'user --', 'rootpw --plaintext'):
            self.assertNotIn(forbidden, kickstart)
        self.assertIn('rootpw --lock', kickstart)
        self.assertIn('selinux --enforcing', kickstart)
        runtime = (ROOT / 'installer/unified/prepare-runtime.sh').read_text()
        self.assertIn('--add anaconda --omit bootc', runtime)
        self.assertIn('lsinitrd -m "$initrd"', runtime)
        self.assertIn('layers/shared/initramfs.yml', recipe)
        self.assertNotIn('--omit bootc', recipe)
        self.assertIn('file_system_type = xfs', runtime)
        self.assertIn('default_scheme = LVM', runtime)
        self.assertIn('root_device_types = LVM MD PARTITION DISK LVM_THINP', runtime)
        self.assertIn('python3 /tmp/storage-policy.py', runtime)
        self.assertIn('default_partitioning =\n    / (min 10 GiB)', runtime)
        self.assertNotIn('/home (', runtime)
        iso_config = (ROOT / 'installer/unified/iso.yaml').read_text()
        self.assertIn('selinux=1 enforcing=0', iso_config)
        self.assertNotIn('selinux=0', iso_config)


class NativeEFI(unittest.TestCase):
    firmware = ('BootCurrent: 000A\nBootOrder: 000A,0001\n'
                'Boot0001* UEFI Misc Device\n'
                'Boot000A* Fedora\tHD(1,GPT,uuid,0x800,0x12c000)/\\EFI\\fedora\\shimx64.efi')
    package = 'bootupd-0.3.2-1.fc44.current1.x86_64'
    status = ('Running as unit: bootupd.service\r\n'
              '{"components":{"EFI":{"installed":{"version":"grub2 1:2.12-84.fc45,shim 16.1-7"}}}}')

    def receipts(self, firmware=firmware, before='', after='', status=status, rc=0):
        return [dict(command=cmd, rc=rc if index == 3 else 0, stdout=text, stderr='')
                for index, (cmd, text) in enumerate(zip(vm.BOOTLOADER_PROBES,
                                                        (self.package, firmware, before, status, after)))]

    def check_bootloader(self, *args, **kwargs):
        return vm.bootloader_summary(self.receipts(*args, **kwargs))

    def test_guest_captures_status_and_both_unit_checks_even_on_failure(self):
        rows = self.receipts(rc=1)
        rows[3]['stderr'] = 'error: missing field rpm_evr'
        replies = [subprocess.CompletedProcess([], r['rc'], r['stdout'], r['stderr']) for r in rows]
        with patch('subprocess.run', side_effect=replies) as run, patch('builtins.print') as emit:
            exec(vm.bootloader_program(), {})
        self.assertEqual(json.loads(emit.call_args.args[0]), rows)
        units = 'systemctl list-units --failed --no-pager --no-legend --plain bootloader-update.service bootupd.service'
        expected = ['rpm -q bootupd', 'sudo efibootmgr -v', units, 'sudo bootupctl status --json', units]
        self.assertEqual(run.call_args_list, [call(cmd.split(), capture_output=True, text=True) for cmd in expected])
        self.assertFalse(vm.bootloader_summary(rows)['passed'])

    def test_incomplete_or_corrupt_guest_evidence_cannot_pass(self):
        rows = self.receipts()
        for invalid in (None, rows[:-1], rows[::-1], rows + rows[-1:],
                        [dict(rows[0], rc=False)] + rows[1:], [{}] + rows[1:]):
            with self.assertRaisesRegex(RuntimeError, 'incomplete bootloader'):
                vm.bootloader_summary(invalid)
        for text in (self.status + 'garbage', self.status.replace('EFI', 'E[  18.4] audit: type=1131\nFI')):
            self.assertFalse(self.check_bootloader(status=text)['passed'])

    def test_active_shim_and_native_status_survive_both_efibootmgr_formats(self):
        for firmware in (self.firmware, self.firmware.replace('/\\EFI', '/File(\\EFI') + ')'):
            result = self.check_bootloader(firmware)
            self.assertEqual(result['package'], self.package)
            self.assertEqual(result['boot_current'], '000A')
            self.assertEqual(result['installed'], 'grub2 1:2.12-84.fc45,shim 16.1-7')
            vm.require_bootloader_health({'bootstrap': result})

    def test_systemd_announcement_is_optional_and_can_include_an_invocation_id(self):
        for text in (self.status.splitlines()[1], self.status.replace('.service', '.service; invocation ID: ' + 'a'*32)):
            self.assertTrue(self.check_bootloader(status=text)['passed'])

    def test_active_shim_must_match_arm_machine(self):
        with self.assertRaisesRegex(RuntimeError, 'active UEFI'):
            vm.bootloader_summary(self.receipts(), 'aarch64')
        rows = self.receipts(self.firmware.replace('shimx64', 'shimaa64'))
        self.assertTrue(vm.bootloader_summary(rows, 'aarch64')['passed'])
        with self.assertRaisesRegex(RuntimeError, 'active UEFI'):
            vm.bootloader_summary(rows, 'x86_64')

    def test_removable_fallback_or_lost_firmware_entry_cannot_qualify(self):
        for firmware in (self.firmware.replace('Current: 000A', 'Current: 0001'),
                         self.firmware.replace('Order: 000A,', 'Order: '),
                         self.firmware.replace('000A*', '000A '),
                         self.firmware.replace('fedora', 'almalinux'),
                         self.firmware.replace('shimx64.efi', 'shimx64.efi.old')):
            with self.subTest(firmware=firmware), self.assertRaisesRegex(RuntimeError, 'active UEFI'):
                self.check_bootloader(firmware)

    def test_return_to_older_reader_and_failed_units_are_release_blocking(self):
        for error in (dict(before='bootupd.service loaded failed failed'),
                      dict(after='bootloader-update.service loaded failed failed'),
                      dict(status='error: Loading saved state: missing field rpm_evr', rc=1),
                      dict(rc=1), dict(status='{}'), dict(status='{"components": ["EFI"]}')):
            with self.subTest(error=error):
                result = self.check_bootloader(**error)
                self.assertFalse(result['passed'])
                with self.assertRaisesRegex(RuntimeError, 'rebase-rollback'):
                    vm.require_bootloader_health({'rebase-rollback': result, 'recovery-bootstrap': self.check_bootloader()})

    def test_fedora_assets_for_each_architecture_and_missing_asset(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            font = root / 'usr/share/grub/unicode.pf2'
            font.parent.mkdir(parents=True)
            font.write_text('font')
            for arch, suffix in [('x86_64', 'x64'), ('aarch64', 'aa64')]:
                destination = root / 'boot/efi/EFI/fedora'
                updates = root / 'usr/lib/bootupd/updates/EFI/fedora'
                package = root / 'usr/lib/efi/shim/test/EFI/fedora'
                updates.mkdir(parents=True, exist_ok=True)
                package.mkdir(parents=True, exist_ok=True)
                names = [f'shim{suffix}.efi', f'mm{suffix}.efi', f'gcd{suffix}.efi']
                for name in names:
                    ((package if name.startswith('shim') else updates) / name).write_text(name)
                args = ['bash', str(ROOT / 'installer/alma10-server/prepare-efi.sh'), str(root), 'fedora', arch]
                result = subprocess.run(args, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                for name in names:
                    self.assertEqual((destination / name).read_text(), name)
                (destination / names[2]).unlink()
                (updates / names[2]).unlink()
                (updates / f'grub{suffix}.efi').write_text('not CD boot')
                result = subprocess.run(args, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)


if __name__ == '__main__':
    unittest.main()
