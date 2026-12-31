#!/usr/bin/env python3
"""Exercise the real helper and offline systemctl; never contact host PID 1."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
PAYLOAD = REPO / "files/workstation/shared"
HELPER = PAYLOAD / "usr/libexec/current-workstation-dm-apply"
FIXTURES = Path(__file__).parent / "fixtures/workstation"
DESKTOPS = {"gnome": "gdm.service", "cosmic": "cosmic-greeter.service", "kde": "sddm.service"}
UNITS = (*DESKTOPS.values(), "greetd.service")


class Reconciliation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.system = self.root / "etc/systemd/system"
        shutil.copytree(PAYLOAD / "usr", self.root / "usr")
        for path in ("etc/systemd/system", "etc/gdm", "etc/greetd", "usr/bin",
                     "usr/lib/pam.d", "usr/share/wayland-sessions", "mock-bin"):
            (self.root / path).mkdir(parents=True, exist_ok=True)
        for unit in UNITS + ("graphical.target",):
            shutil.copyfile(FIXTURES / unit, self.root / "usr/lib/systemd/system" / unit)
        for binary in ("sddm", "sddm-greeter-qt6", "kwin_wayland", "startplasma-wayland",
                       "gdm", "gnome-session", "greetd", "start-cosmic", "cosmic-comp",
                       "cosmic-greeter-start", "cosmic-greeter-daemon"):
            self.write("usr/bin/" + binary, "#!/bin/sh\nexit 0\n", executable=True)
        self.write("etc/gdm/custom.conf", "[daemon]\n")
        shutil.copyfile(REPO / "files/cosmic/shared/etc/greetd/cosmic-greeter.toml",
                        self.root / "etc/greetd/cosmic-greeter.toml")
        self.write("usr/lib/pam.d/cosmic-greeter", "auth optional pam_gnome_keyring.so\n")
        for desktop, binary in (("gnome", "gnome-session"), ("cosmic", "start-cosmic")):
            self.write(f"usr/share/wayland-sessions/{desktop}.desktop",
                       f"[Desktop Entry]\nName={desktop.upper()}\n"
                       f"Exec=/usr/bin/{binary}\nDesktopNames={desktop.upper()}\n")
        self.write("usr/libexec/plasma-dbus-run-session-if-needed", "#!/bin/sh\nexit 0\n", executable=True)
        self.write("etc/pam.d/sddm", "auth substack password-auth\n")
        self.write("etc/pam.d/sddm-greeter", "auth required pam_permit.so\n")
        for path in ("usr/libexec/sddm-helper", "usr/libexec/sddm-helper-start-wayland",
                     "etc/sddm/wayland-session"):
            self.write(path, "#!/bin/sh\nexit 0\n", executable=True)
        self.write("usr/lib/sddm/sddm.conf.d/plasma-wayland.conf",
                   "[General]\nDisplayServer=wayland\n[Wayland]\n"
                   "CompositorCommand=kwin_wayland --no-global-shortcuts --no-lockscreen\n")
        self.write("usr/share/wayland-sessions/plasma.desktop",
                   "[Desktop Entry]\nDesktopNames=KDE\nTryExec=/usr/bin/startplasma-wayland\n"
                   "Exec=/usr/libexec/plasma-dbus-run-session-if-needed /usr/bin/startplasma-wayland\n")
        # Forward only explicit --root operations to the real systemctl. Any
        # accidental start/stop/reload or host operation is a test failure.
        self.write("mock-bin/systemctl", """#!/usr/bin/env bash
set -euo pipefail
[[ "$1" == "--root=$TEST_ROOT" ]] || { echo 'unsafe systemctl call' >&2; exit 90; }
[[ "$2" == --no-reload ]] || exit 91
case "$3" in unmask|enable|disable|set-default) ;; *) exit 92 ;; esac
printf '%s\\n' "$*" >> "$TEST_ROOT/systemctl-calls"
if [[ "$3" == "${TEST_FAIL:-}" ]]; then
  echo "injected $3 failure" >&2; exit 1
fi
"$TEST_SYSTEMCTL" "$@"
if [[ "$3" == enable && -n "${TEST_BAD_ALIAS:-}" ]]; then
  ln -sfn "$TEST_BAD_ALIAS" "$TEST_ROOT/etc/systemd/system/display-manager.service"
fi
""", executable=True)
        self.env = dict(os.environ, TEST_ROOT=str(self.root),
                        TEST_SYSTEMCTL=shutil.which("systemctl"),
                        PATH=f"{self.root / 'mock-bin'}:{os.environ['PATH']}")
        self.marker("gnome")

    def write(self, path, content, executable=False):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
        if executable:
            file.chmod(0o755)

    def marker(self, desktop):
        self.write("usr/share/current/workstation/desktop.env", f"CURRENT_DESKTOP={desktop}\n")

    def link(self, name, target):
        path = self.system / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        path.symlink_to(target)

    def run_helper(self, *args, success=True, code=None):
        script = code or 'source "$1"; root_dir="$2"; main "${@:3}"'
        result = subprocess.run(["bash", "-c", script, "test", str(HELPER),
                                 str(self.root), *map(str, args)],
                                env=self.env, text=True, capture_output=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stderr

    def state(self):
        result = {}
        for prefix in ("etc", "var"):
            for file in (self.root / prefix).rglob("*"):
                if file.is_symlink():
                    result[str(file.relative_to(self.root))] = os.readlink(file)
                elif file.is_file():
                    result[str(file.relative_to(self.root))] = file.read_bytes()
        return result

    def assert_owner(self, unit):
        self.assertEqual(os.readlink(self.system / "display-manager.service"),
                         "/usr/lib/systemd/system/" + unit)

    def test_gnome_selects_gdm(self):
        self.run_helper()
        self.assert_owner("gdm.service")

    def generate_boot(self, unit):
        before = self.state()
        early = self.root / "run/systemd/generator.early"
        if early.exists():
            shutil.rmtree(early)
        self.run_helper("--generate", self.root / "run/systemd/generator",
                        early, self.root / "run/systemd/generator.late")
        # The fixture injects root_dir to find its files; production
        # runs with root_dir="" and emits targets under /usr. Absolute
        # fixture paths would be wrongly rooted a second time by
        # systemctl --root, breaking generated default.target.
        for name in (unit, "display-manager.service", "default.target"):
            link = early / name
            target = os.readlink(link)
            self.assertTrue(target.startswith(str(self.root) + "/"), target)
            link.unlink()
            link.symlink_to(target[len(str(self.root)):])
        self.assertEqual(before, self.state())
        return early

    def test_generated_selected_unit_does_not_break_persistent_enable(self):
        # Reproduce the boot failure: generator.early links the selected unit,
        # so systemctl --root enable <unit-name> treats it as a linked unit.
        self.env['SYSTEMD_UNIT_PATH'] = '/run/systemd/generator.early:/etc/systemd/system:/run/systemd/system:/usr/lib/systemd/system'
        for desktop, unit in DESKTOPS.items():
            with self.subTest(desktop=desktop):
                self.marker(desktop)
                early = self.generate_boot(unit)
                before = {p.name: os.readlink(p) for p in early.iterdir() if p.is_symlink()}
                broken = subprocess.run([self.env['TEST_SYSTEMCTL'], '--root=' + str(self.root),
                                         '--no-reload', 'enable', '--force', unit],
                                        env=self.env, text=True, capture_output=True)
                self.assertNotEqual(broken.returncode, 0)
                self.assertIn('linked unit', broken.stderr)
                self.run_helper()
                self.assert_owner(unit)
                self.assertEqual(before, {p.name: os.readlink(p) for p in early.iterdir() if p.is_symlink()})
                calls = (self.root / "systemctl-calls").read_text()
                self.assertIn(
                    f"--no-reload enable --force /usr/lib/systemd/system/{unit}",
                    calls,
                )

    def test_gnome_packaged_contracts_on_alma_lanes(self):
        self.write("usr/sbin/gdm", "#!/bin/sh\nexit 0\n", executable=True)
        for lane in ("alma9", "alma10"):
            with self.subTest(lane=lane):
                shutil.copyfile(FIXTURES / f"gdm-{lane}.service", self.root / "usr/lib/systemd/system/gdm.service")
                if lane == "alma9":
                    self.write("usr/share/wayland-sessions/gnome.desktop",
                               "[Desktop Entry]\nName=GNOME\nExec=gnome-session\nDesktopNames=GNOME\n")
                self.run_helper("--check", "gnome")
                self.run_helper()
                self.assert_owner("gdm.service")

    def test_kde_requires_native_wayland_login_before_replacing_gdm(self):
        self.run_helper()
        self.marker("kde")
        for path in ("etc/pam.d/sddm", "etc/pam.d/sddm-greeter", "etc/sddm/wayland-session",
                     "usr/libexec/sddm-helper", "usr/libexec/sddm-helper-start-wayland",
                     "usr/bin/sddm-greeter-qt6", "usr/lib/sddm/sddm.conf.d/plasma-wayland.conf",
                     "usr/bin/sddm", "usr/bin/kwin_wayland", "usr/bin/startplasma-wayland",
                     "usr/libexec/plasma-dbus-run-session-if-needed"):
            with self.subTest(path=path):
                file = self.root / path
                saved = file.rename(file.with_suffix(".saved"))
                before = self.state()
                self.run_helper(success=False)
                self.assertEqual(before, self.state())
                saved.rename(file)
        # Plasma 5 uses the unversioned greeter.
        (self.root / "usr/bin/sddm-greeter-qt6").rename(self.root / "usr/bin/sddm-greeter")
        self.run_helper("--check", "kde")
        config = self.root / "usr/lib/sddm/sddm.conf.d/plasma-wayland.conf"
        original = config.read_text()
        config.write_text(original.replace("kwin_wayland", "kwin_wayland-missing"))
        self.assertIn("compositor", self.run_helper(success=False))
        self.assert_owner("gdm.service")
        config.write_text(original)
        session = self.root / "usr/share/wayland-sessions/plasma.desktop"
        session.write_text(session.read_text().replace("startplasma-wayland", "startplasma-x11"))
        self.assertIn("invalid Plasma Wayland session", self.run_helper(success=False))
        self.assert_owner("gdm.service")

    def test_cosmic_selects_native_greeter_with_vendor_pam(self):
        self.marker("cosmic")
        self.run_helper()
        self.assert_owner("cosmic-greeter.service")
        self.assertFalse((self.root / "etc/pam.d/cosmic-greeter").exists())

    def test_current_pam_override_is_retired_and_admin_overrides_preserved(self):
        self.marker("cosmic")
        pam = self.root / "etc/pam.d/cosmic-greeter"
        self.write("etc/pam.d/cosmic-greeter",
                   "# Managed by Current from /usr/lib/pam.d/cosmic-greeter\nauth include obsolete\n")
        self.assertIn("retired Current-owned", self.run_helper())
        self.assertFalse(pam.exists())
        self.write("etc/pam.d/cosmic-greeter", "auth include custom-admin\n")
        before = pam.read_bytes()
        self.run_helper()
        self.assertEqual(pam.read_bytes(), before)
        pam.unlink()
        pam.symlink_to(self.root / "usr/lib/pam.d/cosmic-greeter")
        before = self.state()
        self.run_helper()
        self.assertEqual(self.state(), before)
        pam.unlink()
        (self.root / "usr/lib/pam.d/cosmic-greeter").unlink()
        self.write("etc/pam.d/cosmic-greeter", "auth include legacy-local\n")
        self.run_helper()
        self.assertEqual(pam.read_text(), "auth include legacy-local\n")

    def test_current_pam_override_requires_vendor_before_cleanup(self):
        self.marker("cosmic")
        self.write("etc/pam.d/cosmic-greeter",
                   "# Managed by Current from /usr/lib/pam.d/cosmic-greeter\nauth include obsolete\n")
        (self.root / "usr/lib/pam.d/cosmic-greeter").unlink()
        before = self.state()
        self.assertIn("missing vendor PAM", self.run_helper(success=False))
        self.assertEqual(before, self.state())

    def test_selected_masks_are_removed(self):
        for desktop, unit in DESKTOPS.items():
            with self.subTest(desktop=desktop):
                self.marker(desktop)
                self.link(unit, "/dev/null")
                self.link("display-manager.service", "/dev/null")
                self.assertIn("stale mask", self.run_helper())
                self.assertFalse((self.system / unit).is_symlink())
                self.assert_owner(unit)

    def test_managed_selected_unit_links_and_relative_aliases_are_reconciled(self):
        for desktop, unit in DESKTOPS.items():
            self.marker(desktop)
            for target in ("/usr/lib/systemd/system/" + unit,
                           "/usr/lib/systemd/system/greetd.service", "greetd.service"):
                with self.subTest(desktop=desktop, target=target):
                    self.link(unit, target)
                    self.link("display-manager.service", unit)
                    self.run_helper()
                    self.assertFalse((self.system / unit).is_symlink())
                    self.assert_owner(unit)

    def test_competitors_and_absent_package_links_are_disabled(self):
        for target in ("graphical.target", "multi-user.target"):
            for unit in set(UNITS) - {"gdm.service"}:
                self.link(f"{target}.wants/{unit}", "/usr/lib/systemd/system/" + unit)
        (self.root / "usr/lib/systemd/system/greetd.service").unlink()
        self.run_helper()
        for target in ("graphical.target", "multi-user.target"):
            for unit in set(UNITS) - {"gdm.service"}:
                self.assertFalse((self.system / f"{target}.wants/{unit}").is_symlink())

    def test_wrong_dangling_and_masked_aliases_are_repaired(self):
        for target in ("/usr/lib/systemd/system/cosmic-greeter.service", "/dev/null"):
            self.link("display-manager.service", target)
            self.run_helper()
            self.assert_owner("gdm.service")
        (self.root / "usr/lib/systemd/system/cosmic-greeter.service").unlink()
        self.link("display-manager.service", "/usr/lib/systemd/system/cosmic-greeter.service")
        self.run_helper()
        self.assert_owner("gdm.service")

    def test_alias_verification_rejects_wrong_dangling_and_masked(self):
        for target, message in (("/usr/lib/systemd/system/greetd.service", "wrong or masked"),
                                ("/etc/systemd/system/gdm.service", "dangling"),
                                ("/dev/null", "wrong or masked")):
            self.link("display-manager.service", target)
            log = self.run_helper(success=False, code='source "$1"; root_dir="$2"; validate_destination; verify_alias')
            self.assertIn(message, log)

    def test_missing_destination_preserves_previous_state(self):
        self.link("display-manager.service", "/usr/lib/systemd/system/cosmic-greeter.service")
        (self.root / "usr/lib/systemd/system/gdm.service").unlink()
        before = self.state()
        self.assertIn("missing destination unit", self.run_helper(success=False))
        self.assertEqual(before, self.state())

    def test_invalid_marker_preserves_state_and_is_not_executed(self):
        self.link("display-manager.service", "/usr/lib/systemd/system/gdm.service")
        for value in ("", "unknown", f"$(touch {self.root}/executed)"):
            self.marker(value)
            before = self.state()
            self.assertIn("invalid CURRENT_DESKTOP", self.run_helper(success=False))
            self.assertEqual(before, self.state())
        self.assertFalse((self.root / "executed").exists())

    def test_missing_marker_and_config_are_diagnosed_before_cleanup(self):
        self.link("display-manager.service", "/usr/lib/systemd/system/gdm.service")
        (self.root / "usr/share/current/workstation/desktop.env").unlink()
        before = self.state()
        self.assertIn("marker is missing", self.run_helper(success=False))
        self.assertEqual(before, self.state())
        self.marker("cosmic")
        (self.root / "etc/greetd/cosmic-greeter.toml").unlink()
        before = self.state()
        self.assertIn("missing COSMIC configuration", self.run_helper(success=False))
        self.assertEqual(before, self.state())

    def test_invalid_config_and_unit_command_preserve_state(self):
        self.marker("cosmic")
        self.link("display-manager.service", "/usr/lib/systemd/system/gdm.service")
        file = self.root / "etc/greetd/cosmic-greeter.toml"
        original = file.read_text()
        file.write_text(original.replace('command = "cosmic-greeter-start"', 'command = "gnome-session"'))
        before = self.state()
        self.assertIn("invalid COSMIC", self.run_helper(success=False))
        self.assertEqual(before, self.state())
        file.write_text(original)
        unit = self.root / "usr/lib/systemd/system/cosmic-greeter.service"
        unit.write_text(unit.read_text().replace("/etc/greetd/cosmic-greeter.toml", "/etc/greetd/config.toml"))
        self.assertIn("unexpected COSMIC ExecStart", self.run_helper(success=False))

    def test_failed_enable_and_bad_alias_restore_alias_and_mask(self):
        self.marker("cosmic")
        self.link("cosmic-greeter.service", "/dev/null")
        self.link("display-manager.service", "/usr/lib/systemd/system/gdm.service")
        for settings in ({"TEST_FAIL": "enable"}, {"TEST_BAD_ALIAS": "/dev/null"},
                         {"TEST_BAD_ALIAS": "/usr/lib/systemd/system/gdm.service"}):
            with self.subTest(settings=settings):
                self.env.update(settings)
                before = self.state()
                log = self.run_helper(success=False)
                self.assertIn("restoring previous alias", log)
                self.assertEqual(before, self.state())
                for key in settings:
                    self.env.pop(key)

    def test_disable_and_default_target_failures_are_visible(self):
        for operation in ("disable", "set-default"):
            self.env["TEST_FAIL"] = operation
            self.assertIn(f"injected {operation} failure", self.run_helper(success=False))

    def test_repeated_switches_are_idempotent_and_preserve_preferences(self):
        self.write("var/home/operator/.config/preference", "keep me\n")
        self.write("var/lib/AccountsService/users/operator", "[User]\nSession=gnome\n")
        self.write("var/lib/cosmic-greeter/.config/cosmic/com.system76.CosmicGreeter/v1/users", "remember COSMIC\n")
        self.write("var/lib/sddm/state.conf", "[Last]\nSession=gnome.desktop\n")
        preferences = {k: v for k, v in self.state().items() if k.startswith("var/")}
        sessions = self.root / "usr/share/wayland-sessions"
        entries = {file.name: file.read_bytes() for file in sessions.glob("*.desktop")}
        vendor = self.root / "usr/lib/systemd/system"
        previous = "gdm.service"
        self.link("display-manager.service", "/usr/lib/systemd/system/" + previous)
        for desktop in ("cosmic", "gnome", "kde", "cosmic", "kde", "gnome"):
            unit = DESKTOPS[desktop]
            with self.subTest(previous=previous, destination=unit):
                # Replace the image's units, session and marker, retaining /etc and /var.
                for name in UNITS:
                    (vendor / name).unlink(missing_ok=True)
                shutil.copyfile(FIXTURES / unit, vendor / unit)
                if desktop == "cosmic":
                    shutil.copyfile(FIXTURES / "greetd.service", vendor / "greetd.service")
                for name in entries:
                    (sessions / name).unlink(missing_ok=True)
                session = "plasma.desktop" if desktop == "kde" else desktop + ".desktop"
                (sessions / session).write_bytes(entries[session])
                marker = "usr/share/current/workstation/desktop.env"
                shutil.copyfile(REPO / "files" / desktop / "shared" / marker, self.root / marker)
                self.assert_owner(previous)
                self.link(unit, "/dev/null")
                self.link("default.target", "/usr/lib/systemd/system/multi-user.target")
                self.link("graphical.target.wants/" + previous, "/usr/lib/systemd/system/" + previous)
                self.link("graphical.target.requires/" + previous, "/usr/lib/systemd/system/" + previous)
                self.link("multi-user.target.requires/" + previous, "../" + previous)
                early = self.generate_boot(unit)
                for target in ("graphical.target", "multi-user.target"):
                    self.assertEqual(os.readlink(early / (target + ".requires") / previous), "/dev/null")
                self.run_helper()
                self.assert_owner(unit)
                self.assertFalse((self.system / unit).is_symlink())
                self.assertEqual(os.readlink(self.system / "default.target"),
                                 "/usr/lib/systemd/system/graphical.target")
                for directory in ("graphical.target.wants", "graphical.target.requires",
                                  "multi-user.target.requires"):
                    self.assertFalse((self.system / directory / previous).is_symlink())
                before = self.state()
                self.generate_boot(unit)
                self.run_helper()
                self.assertEqual(before, self.state())
                self.assertEqual(preferences, {k: v for k, v in before.items() if k.startswith("var/")})
            previous = unit

    def test_failed_kde_selection_preserves_requirements_and_admin_links(self):
        self.marker("kde")
        self.link("display-manager.service", "/usr/lib/systemd/system/gdm.service")
        self.link("sddm.service", "/dev/null")
        self.link("graphical.target.requires/gdm.service", "/usr/lib/systemd/system/gdm.service")
        self.link("graphical.target.requires/greetd.service", "/opt/local/greetd.service")
        self.link("multi-user.target.requires/custom.service", "/opt/local/custom.service")
        for unit in ("gdm.service", "greetd.service"):
            (self.root / "usr/lib/systemd/system" / unit).unlink()
        before = self.state()
        early = self.generate_boot("sddm.service")
        self.assertFalse((early / "graphical.target.requires/greetd.service").is_symlink())
        self.env["TEST_FAIL"] = "enable"
        self.assertIn("restoring previous alias", self.run_helper(success=False))
        self.assertEqual(before, self.state())
        self.env.pop("TEST_FAIL")
        self.run_helper()
        self.assert_owner("sddm.service")
        for path in ("graphical.target.requires/greetd.service", "multi-user.target.requires/custom.service"):
            self.assertEqual(os.readlink(self.system / path), before["etc/systemd/system/" + path])

    def test_opt_out_preserves_everything_and_generates_nothing(self):
        self.write("etc/current/workstation-dm-unmanaged", "")
        self.link("gdm.service", "/dev/null")
        self.link("display-manager.service", "/usr/lib/systemd/system/greetd.service")
        before = self.state()
        self.assertIn("administrator owns", self.run_helper())
        early = self.root / "early"
        self.run_helper("--generate", self.root / "normal", early, self.root / "late")
        self.assertFalse(early.exists())
        self.assertEqual(before, self.state())

    def test_unrelated_administrator_units_are_preserved(self):
        self.link("unrelated.service", "/dev/null")
        self.run_helper()
        self.assertEqual(os.readlink(self.system / "unrelated.service"), "/dev/null")
        self.link("display-manager.service", "/usr/lib/systemd/system/lightdm.service")
        before = self.state()
        self.assertIn("administrator alias", self.run_helper(success=False))
        self.assertEqual(before, self.state())
        self.link("display-manager.service", "/opt/administrator/gdm.service")
        before = self.state()
        self.assertIn("administrator alias", self.run_helper(success=False))
        self.assertEqual(before, self.state())
        (self.system / "display-manager.service").unlink()
        self.write("etc/systemd/system/gdm.service", "[Service]\nExecStart=/custom\n")
        before = self.state()
        self.assertIn("administrator unit override", self.run_helper(success=False))
        self.assertEqual(before, self.state())

    def test_generator_selects_before_retained_state_and_gates_start(self):
        for desktop, unit in DESKTOPS.items():
            self.marker(desktop)
            self.link(unit, "/dev/null")
            self.link("display-manager.service", "/usr/lib/systemd/system/greetd.service")
            before = self.state()
            early = self.root / f"early-{desktop}"
            self.run_helper("--generate", self.root / "normal", early, self.root / "late")
            self.assertEqual(before, self.state())
            self.assertEqual(os.readlink(early / "display-manager.service"),
                             str(self.root / "usr/lib/systemd/system" / unit))
            for competitor in set(UNITS) - {unit}:
                self.assertEqual(os.readlink(early / competitor), "/dev/null")
            dropin = (early / (unit + ".d/50-current-workstation.conf")).read_text()
            self.assertIn("Requires=current-workstation-dm-apply.service", dropin)
            self.assertIn("After=current-workstation-dm-apply.service", dropin)

    def test_build_checks_validate_expected_family_and_wiring(self):
        for desktop in DESKTOPS:
            self.marker(desktop)
            before = self.state()
            self.run_helper("--check", desktop)
            self.assertEqual(before, self.state())
            self.assertIn("expected desktop", self.run_helper("--check", "other", success=False))
        service = self.root / "usr/lib/systemd/system/current-workstation-dm-apply.service"
        service.write_text(service.read_text().replace("RemainAfterExit=yes", "RemainAfterExit=no"))
        self.assertIn("ordering contract", self.run_helper("--check", "kde", success=False))

    def test_real_systemd_dependency_graph_has_no_cycle(self):
        # Keep native DM/graphical units, with minimal dependency services for an
        # offline root. systemd-analyze performs the actual transaction check.
        for name in ("multi-user.target", "basic.target", "sysinit.target", "local-fs.target",
                     "shutdown.target", "network.target", "systemd-user-sessions.service",
                     "plymouth-quit-wait.service", "plymouth-quit.service", "plymouth-start.service",
                     "getty@.service", "kmscon@.service", "ksmcon@.service", "rc-local.service",
                     "cosmic-greeter-daemon.service"):
            content = "[Unit]\nDescription=Fixture dependency\n"
            if name.endswith(".service"):
                content += "[Service]\nExecStart=/usr/bin/gdm\n"
            self.write("usr/lib/systemd/system/" + name, content)
        self.link("multi-user.target.wants/current-workstation-dm-apply.service",
                  "/usr/lib/systemd/system/current-workstation-dm-apply.service")
        self.write("etc/os-release", "ID=fedora\n")
        for desktop in DESKTOPS:
            self.marker(desktop)
            competitor = "gdm.service" if desktop == "kde" else "sddm.service"
            requirement = "graphical.target.requires/" + competitor
            self.link(requirement, "/usr/lib/systemd/system/" + competitor)
            early = self.root / f"verify-{desktop}"
            self.run_helper("--generate", self.root / "normal", early, self.root / "late")
            # --root interprets each absolute load directory within the fixture.
            env = dict(os.environ, SYSTEMD_UNIT_PATH=f"/{early.name}:/etc/systemd/system:/usr/lib/systemd/system")
            result = subprocess.run(["systemd-analyze", "--root=" + str(self.root),
                                     "--generators=no", "--man=no", "verify", "graphical.target"],
                                    env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("cycle", result.stderr.lower())
            # Without the early override, the old masked manager breaks the
            # transaction before persistent repair can run.
            (early / requirement).unlink()
            blocked = subprocess.run(result.args, env=env, text=True, capture_output=True)
            self.assertNotEqual(blocked.returncode, 0, blocked.stderr)
            self.assertIn(competitor, blocked.stderr)
            (self.system / requirement).unlink()
            # Prove this verification actually traverses the selected manager's
            # Requires/After edge, rather than just parsing graphical.target.
            service = self.root / "usr/lib/systemd/system/current-workstation-dm-apply.service"
            original = service.read_text()
            service.write_text(original.replace("After=local-fs.target", "After=graphical.target"))
            broken = subprocess.run(["systemd-analyze", "--root=" + str(self.root),
                                     "--generators=no", "--man=no", "verify", "graphical.target"],
                                    env=env, text=True, capture_output=True)
            self.assertIn("cycle", broken.stderr.lower())
            service.write_text(original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
