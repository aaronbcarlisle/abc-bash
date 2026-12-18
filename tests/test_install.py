"""Tests for install.sh and the dotfiles it installs: python -m unittest discover -s tests

Every run uses a temp HOME and a temp skel directory, with fakes for uname, winget and the other
package managers first on PATH: nothing touches the real home, a package manager or the network.
"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
IS_WINDOWS = os.name == "nt"
TIMEOUT = 120

# Name in $HOME (and in the skel directory) -> name in the repo.
DOTFILES = {
    ".bashrc": ".bashrc",
    ".bash_profile": ".bash_profile",
    ".profile": ".profile",
    ".inputrc": "inputrc",
    ".wezterm.lua": ".wezterm.lua",
}
# Git for Windows puts ~/bin on PATH itself, twice in login shells, so only Linux can count it there.
HOME_BIN = () if IS_WINDOWS else ("bin",)
PATH_DIRS = (".local/bin", ".dotnet/tools", ".deno/bin", *HOME_BIN)
PROMPT = "Install WezTerm? (y/n) [y]"
DOWNLOAD_URL = "https://wezterm.org/installation.html"
WINDOWS_UNAMES = ("MINGW64_NT-10.0-26100", "MSYS_NT-10.0-26100", "CYGWIN_NT-10.0-26100")
# Anything that could install software or reach the network; each fake only logs its call.
LOGGED_TOOLS = ("apt", "apt-get", "brew", "choco", "curl", "dnf", "flatpak", "pacman", "scoop", "snap", "sudo",
                "wget", "yum", "zypper")

DUMP_PATH = r"""printf 'HOME=%s\n' "$HOME"; printf '%s\n' "$PATH" | tr ':' '\n' | sed 's/^/PATH=/'"""


def git_bash():
    """Git for Windows' bin/bash.exe, so that WSL's bash in System32 is never picked up."""
    exec_path = subprocess.run(["git", "--exec-path"], capture_output=True, encoding="utf-8",
                               check=True).stdout.strip()
    return str(Path(exec_path).parents[2] / "bin" / "bash.exe")  # <root>/mingw64/libexec/git-core


BASH = git_bash() if IS_WINDOWS else shutil.which("bash")
SH = BASH if IS_WINDOWS else shutil.which("sh")


class Sandbox:
    def __init__(self):
        self.root = Path(os.path.realpath(tempfile.mkdtemp(prefix="abc-bash-test-")))
        self.home = self.root / "home dir"  # Windows user names often hold a space
        self.skel = self.root / "skel"
        self.bin = self.root / "bin"
        self.call_log = self.root / "calls.log"
        self.gitconfig = self.root / "gitconfig"
        for directory in (self.home, self.skel, self.bin):
            directory.mkdir()
        # Git for Windows' default, under which git converts line endings unless told not to.
        self.gitconfig.write_bytes(b"[core]\n\tautocrlf = true\n")
        for name in LOGGED_TOOLS:
            self.logged_fake(name)

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # --- files ----------------------------------------------------------------
    def repo(self, name):
        return (REPO_ROOT / DOTFILES[name]).read_bytes()

    def read(self, name):
        return (self.home / name).read_bytes()

    def put(self, name, data):
        (self.home / name).write_bytes(data)

    def put_skel(self, name, data):
        (self.skel / name).write_bytes(data)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.home.iterdir() if p.is_file()}

    def backups(self, name=""):
        return {n: data for n, data in self.snapshot().items() if ".bak." in n and n.startswith(name)}

    # --- fakes ----------------------------------------------------------------
    def fake(self, name, body, directory=None):
        path = (directory or self.bin) / name
        path.write_bytes(("#!/bin/sh\n" + body + "\n").encode("utf-8"))
        path.chmod(0o755)

    def logged_fake(self, name, code=0):
        self.fake(name, 'printf \'%%s\\n\' "%s $*" >> "$CALL_LOG"\nexit %d' % (name, code))

    def fake_uname(self, system):
        self.fake("uname", 'echo "%s"' % system)

    def calls(self):
        if not self.call_log.is_file():
            return []
        return self.call_log.read_text(encoding="utf-8").splitlines()

    # --- running --------------------------------------------------------------
    def env(self, path):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BASH_FUNC_")}
        # ORIGINAL_PATH and friends would let Git Bash's /etc/profile rebuild the caller's PATH.
        for key in ("BASH_ENV", "ENV", "CDPATH", "PROMPT_COMMAND", "SHELLOPTS", "BASHOPTS", "ORIGINAL_PATH",
                    "MSYSTEM", "MSYS2_PATH_TYPE", "GIT_DIR", "GIT_WORK_TREE"):
            env.pop(key, None)
        env.update({
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "APPDATA": str(self.root / "appdata"),
            "LOCALAPPDATA": str(self.root / "localappdata"),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "GIT_CONFIG_GLOBAL": str(self.gitconfig),
            "GIT_CONFIG_NOSYSTEM": "1",
            "ABC_BASH_SKEL": str(self.skel),
            "FAKE_BIN": str(self.bin),
            "CALL_LOG": str(self.call_log),
            "PATH": path,
        })
        return env

    def run(self, argv, env, stdin=b""):
        # Bytes, because text mode would turn "\n" into "\r\n" on Windows. A new session keeps an
        # interactive bash from taking over the terminal the tests run in.
        proc = subprocess.run(argv, input=stdin, capture_output=True, env=env, cwd=str(REPO_ROOT),
                              timeout=TIMEOUT, start_new_session=True)
        proc.stdout = proc.stdout.decode("utf-8", "replace")
        proc.stderr = proc.stderr.decode("utf-8", "replace")
        proc.output = re.sub(r"\x1b\[[0-9;]*m", "", proc.stdout + proc.stderr)
        return proc

    def path_without(self, *tools):
        """The caller's PATH with `tools` hidden. A directory holding one is dropped, except a system
        directory on Linux, which is replaced by links to its other programs."""
        names = {tool + ext for tool in tools for ext in ("", ".exe", ".cmd", ".bat")}
        dirs = []
        for d in os.environ.get("PATH", "").split(os.pathsep):
            if not d:
                continue
            if not any(os.path.isfile(os.path.join(d, n)) for n in names):
                dirs.append(d)
            elif not IS_WINDOWS and os.path.isfile(os.path.join(d, "sh")):
                shadow = tempfile.mkdtemp(prefix="path-", dir=self.root)
                for entry in os.listdir(d):
                    if entry not in names:
                        os.symlink(os.path.join(d, entry), os.path.join(shadow, entry))
                dirs.append(shadow)
        return os.pathsep.join(dirs)

    def install(self, *args, stdin=b"", skel_override=True, redirect=""):
        env = self.env(self.path_without("wezterm", "winget"))
        if not skel_override:
            del env["ABC_BASH_SKEL"]
        # The fakes go on PATH inside the shell: Git Bash's launcher puts its own directories ahead of
        # anything inherited, which would hide the fake uname.
        prepend = 'PATH="$(cd "$FAKE_BIN" && pwd):$PATH"; export PATH; '
        probe = self.run([SH, "-c", prepend + 'pwd_bin=$(cd "$FAKE_BIN" && pwd); for t in winget wezterm; do '
                          'found=$(command -v $t) || continue; [ "$found" = "$pwd_bin/$t" ] || echo "$found"; done'],
                         env)
        if probe.returncode != 0 or probe.stdout.strip():
            raise AssertionError("a real winget or wezterm is reachable: " + probe.output)
        script = str(REPO_ROOT / "install.sh").replace("\\", "/")
        return self.run([SH, "-c", prepend + 'exec sh "$0" "$@" ' + redirect, script, *args], env, stdin)

    def user_shell(self, *argv, **extra):
        """Run a shell the way a new terminal would, from a PATH that holds only system directories."""
        if IS_WINDOWS:
            root = os.environ["SystemRoot"]
            path = os.pathsep.join([os.path.join(root, "System32"), root])
        else:
            path = "/usr/local/bin:/usr/bin:/bin"
        env = self.env(path)
        env.update(extra)
        return self.run(list(argv), env)


class SandboxTestCase(unittest.TestCase):
    def setUp(self):
        self.box = self.sandbox()

    def sandbox(self):
        box = Sandbox()
        self.addCleanup(box.cleanup)
        return box

    def install_ok(self, box, *args, **kwargs):
        result = box.install(*args, **kwargs)
        self.assertEqual(result.returncode, 0, result.output)
        return result

    def assertRepoCopy(self, box, name, result):
        self.assertTrue(box.read(name) == box.repo(name), "~/%s is not the repo copy\n%s" % (name, result.output))

    def assertReplaced(self, box, name, original, result):
        self.assertRepoCopy(box, name, result)
        backups = box.backups(name)
        self.assertEqual(len(backups), 1, result.output)
        backup_name, data = backups.popitem()
        self.assertRegex(backup_name, "^" + re.escape(name) + r"\.bak\.\d{14}$")
        self.assertEqual(data, original)

    def assertLeftAlone(self, box, name, original, result):
        self.assertTrue(box.read(name) == original, "~/%s was changed\n%s" % (name, result.output))
        self.assertEqual(box.backups(name), {}, result.output)


class SkelReplacementTest(SandboxTestCase):
    def distro_default(self, name):
        return ("# distro default %s\n" % name).encode("utf-8")

    def test_skel_identical_files_are_backed_up_and_replaced_without_force(self):
        self.box.fake("wezterm", "exit 0")
        for name in DOTFILES:
            self.box.put_skel(name, self.distro_default(name))
            self.box.put(name, self.distro_default(name))
        result = self.install_ok(self.box, "--wezterm")
        for name in DOTFILES:
            with self.subTest(name=name):
                self.assertReplaced(self.box, name, self.distro_default(name), result)
        self.assertNotIn("(y/n)", result.output)
        before = self.box.snapshot()
        second = self.install_ok(self.box, "--wezterm")
        self.assertEqual(self.box.snapshot(), before, second.output)

    def test_only_an_exact_copy_of_the_same_skel_file_is_replaced(self):
        for name in (".bashrc", ".profile", ".bash_profile"):
            self.box.put_skel(name, self.distro_default(name))
        originals = {
            ".profile": self.distro_default(".profile") + b"export MINE=1\n",
            ".bash_profile": self.distro_default(".profile"),  # matches skel, but another file's
            ".inputrc": b"# mine, and skel has no .inputrc\n",
        }
        for name, data in originals.items():
            self.box.put(name, data)
        self.box.put(".bashrc", self.distro_default(".bashrc"))
        result = self.install_ok(self.box)
        self.assertReplaced(self.box, ".bashrc", self.distro_default(".bashrc"), result)
        for name, data in originals.items():
            with self.subTest(name=name):
                self.assertLeftAlone(self.box, name, data, result)

    def test_skel_directory_defaults_to_etc_skel(self):
        cat = subprocess.run([BASH, "-c", "cat /etc/skel/.bashrc"], capture_output=True)
        if cat.returncode != 0:
            self.skipTest("this system has no /etc/skel/.bashrc")
        original = cat.stdout
        self.box.put(".bashrc", original)
        result = self.install_ok(self.box, skel_override=False)
        self.assertReplaced(self.box, ".bashrc", original, result)

    def test_crlf_copies_are_not_byte_identical(self):
        self.box.put_skel(".bashrc", self.distro_default(".bashrc"))
        self.box.put_skel(".profile", self.distro_default(".profile"))
        crlf_skel = self.distro_default(".profile").replace(b"\n", b"\r\n")
        crlf_repo = self.box.repo(".bash_profile").replace(b"\n", b"\r\n")
        self.box.put(".bashrc", self.distro_default(".bashrc"))
        self.box.put(".profile", crlf_skel)
        self.box.put(".bash_profile", crlf_repo)
        result = self.install_ok(self.box)
        self.assertReplaced(self.box, ".bashrc", self.distro_default(".bashrc"), result)
        self.assertLeftAlone(self.box, ".profile", crlf_skel, result)
        self.assertLeftAlone(self.box, ".bash_profile", crlf_repo, result)
        self.assertNotIn("~/.bash_profile is up to date", result.output)


class NoCmpTest(SandboxTestCase):
    def setUp(self):
        super().setUp()
        self.box.fake("cmp", "echo 'cmp: command not found' >&2\nexit 127")
        self.box.fake("wezterm", "exit 0")

    def test_second_run_without_cmp_reports_everything_up_to_date(self):
        self.install_ok(self.box, "--wezterm")
        before = self.box.snapshot()
        result = self.install_ok(self.box, "--wezterm")
        for name in DOTFILES:
            with self.subTest(name=name):
                self.assertIn("~/%s is up to date" % name, result.output)
        self.assertNotIn("command not found", result.output)
        self.assertEqual(self.box.snapshot(), before, result.output)

    def test_skel_copy_is_replaced_without_cmp(self):
        self.box.put_skel(".bashrc", b"# distro default\n")
        self.box.put(".bashrc", b"# distro default\n")
        result = self.install_ok(self.box)
        self.assertReplaced(self.box, ".bashrc", b"# distro default\n", result)


class WezTermInstallTest(SandboxTestCase):
    def windows_box(self, system=WINDOWS_UNAMES[0], winget_exit=0):
        """A Git Bash machine with no wezterm; winget_exit=None means no winget either."""
        box = self.sandbox()
        box.fake_uname(system)
        if winget_exit is not None:
            box.logged_fake("winget", winget_exit)
        return box

    def assertOfferAccepted(self, box, result):
        self.assertIn(PROMPT, result.output)
        calls = box.calls()
        self.assertEqual(len(calls), 1, "%r\n%s" % (calls, result.output))
        args = calls[0].split()
        self.assertEqual(args[:2], ["winget", "install"])
        self.assertIn("--id wez.wezterm", calls[0])
        self.assertIn("--source winget", calls[0])
        for flag in ("-e", "--accept-package-agreements", "--accept-source-agreements"):
            self.assertIn(flag, args)
        self.assertNotIn("--scope", calls[0])
        self.assertRepoCopy(box, ".wezterm.lua", result)

    def assertCommandPrinted(self, box, result):
        self.assertIn("winget install", result.output)
        self.assertIn("wez.wezterm", result.output)
        self.assertIn("winget", result.stderr, "no warning on stderr\n" + result.output)
        self.assertRepoCopy(box, ".wezterm.lua", result)

    def test_yes_runs_winget_install_on_git_bash_msys_and_cygwin(self):
        for system in WINDOWS_UNAMES:
            with self.subTest(uname=system):
                box = self.windows_box(system)
                result = self.install_ok(box, "--wezterm", stdin=b"y\n")
                self.assertOfferAccepted(box, result)

    def test_empty_reply_and_end_of_input_mean_yes(self):
        for reply in (b"\n", b"\r\n", b""):
            with self.subTest(stdin=reply):
                box = self.windows_box()
                result = self.install_ok(box, "--wezterm", stdin=reply)
                self.assertOfferAccepted(box, result)

    def test_closed_stdin_means_yes(self):
        # A failed read leaves the variable unset under bash, unlike end of input.
        box = self.windows_box()
        result = self.install_ok(box, "--wezterm", redirect="<&-")
        self.assertOfferAccepted(box, result)

    def assertOfferDeclined(self, reply):
        box = self.windows_box()
        result = self.install_ok(box, "--wezterm", stdin=reply)
        self.assertIn(PROMPT, result.output)
        self.assertEqual(box.calls(), [], result.output)
        self.assertRepoCopy(box, ".wezterm.lua", result)

    def test_no_calls_nothing(self):
        self.assertOfferDeclined(b"n\n")

    def test_no_without_newline_or_with_crlf_is_still_no(self):
        for reply in (b"n", b"n\r\n"):
            with self.subTest(stdin=reply):
                self.assertOfferDeclined(reply)

    def test_failing_winget_warns_prints_the_command_and_exits_0(self):
        box = self.windows_box(winget_exit=1)
        result = self.install_ok(box, "--wezterm", stdin=b"y\n")
        self.assertEqual(len(box.calls()), 1, result.output)
        self.assertCommandPrinted(box, result)

    def test_missing_winget_warns_prints_the_command_and_exits_0(self):
        box = self.windows_box(winget_exit=None)
        result = self.install_ok(box, "--wezterm", stdin=b"y\n")
        self.assertEqual(box.calls(), [], result.output)
        self.assertCommandPrinted(box, result)

    def test_linux_prints_the_download_page_and_installs_nothing(self):
        box = self.sandbox()
        box.fake_uname("Linux")
        box.logged_fake("winget")
        result = self.install_ok(box, "--wezterm")
        self.assertIn(DOWNLOAD_URL, result.output)
        self.assertNotIn(PROMPT, result.output)
        self.assertEqual(box.calls(), [], result.output)
        self.assertRepoCopy(box, ".wezterm.lua", result)


class ShellPathTest(SandboxTestCase):
    def setUp(self):
        super().setUp()
        local_bin = self.box.home / ".local" / "bin"
        local_bin.mkdir(parents=True)
        self.box.fake("claude", "echo fake-claude-ran", directory=local_bin)

    def entries(self, result):
        """(HOME, PATH entries) as the shell that ran DUMP_PATH saw them."""
        self.assertEqual(result.returncode, 0, result.output)
        lines = result.stdout.splitlines()
        home = next(line[len("HOME="):] for line in lines if line.startswith("HOME="))
        return home, [line[len("PATH="):] for line in lines if line.startswith("PATH=")]

    def assertPrependedOnce(self, home, entries, directory):
        full = home + "/" + directory
        self.assertEqual(entries.count(full), 1, "%s in %r" % (full, entries))
        self.assertLess(entries.index(full), entries.index("/usr/bin"), "%s is not prepended: %r" % (full, entries))

    def assertFindsClaude(self, result):
        self.assertEqual(result.returncode, 0, result.output)
        self.assertIn("fake-claude-ran", result.stdout.splitlines(), result.output)

    def test_login_shell_finds_claude_after_installing_over_distro_defaults(self):
        for name in (".bashrc", ".bash_profile", ".profile"):
            self.box.put_skel(name, b"# distro default\n")
            self.box.put(name, b"# distro default\n")
        self.install_ok(self.box)
        self.assertFindsClaude(self.box.user_shell(BASH, "-lc", "claude"))

    def test_interactive_non_login_shell_finds_claude(self):
        self.install_ok(self.box)
        self.assertFindsClaude(self.box.user_shell(BASH, "-ic", "claude"))

    def test_login_and_nested_shells_prepend_each_directory_once(self):
        self.install_ok(self.box)
        result = self.box.user_shell(BASH, "-lic", 'bash -ic "$DUMP"', DUMP=DUMP_PATH)
        home, entries = self.entries(result)
        for directory in PATH_DIRS:
            with self.subTest(directory=directory):
                self.assertPrependedOnce(home, entries, directory)

    def test_directory_already_on_path_is_not_added_again(self):
        self.install_ok(self.box)
        preset = (".local/bin", ".dotnet/tools")
        script = 'PATH="$PATH:$HOME/.local/bin:$HOME/.dotnet/tools"; export PATH; exec bash -ic "$DUMP"'
        home, entries = self.entries(self.box.user_shell(BASH, "-c", script, DUMP=DUMP_PATH))
        for directory in preset:
            with self.subTest(directory=directory):
                full = home + "/" + directory
                self.assertEqual(entries.count(full), 1, entries)
                self.assertGreater(entries.index(full), entries.index("/usr/bin"), entries)
        self.assertPrependedOnce(home, entries, ".deno/bin")

    def assertLocalBinFirst(self, home, entries):
        for directory in ("bin", ".dotnet/tools", ".deno/bin"):
            self.assertLess(entries.index(home + "/.local/bin"), entries.index(home + "/" + directory), entries)

    def test_home_bin_is_added_once_behind_local_bin(self):
        self.install_ok(self.box)
        clean = "PATH=/usr/bin:/bin; export PATH; "
        under_sh = clean + '. "$HOME/.profile"; . "$HOME/.profile"; ' + DUMP_PATH
        shells = {
            "login files": (BASH, "-c", clean + '. "$HOME/.bash_profile"; ' + DUMP_PATH),
            "non-login": (BASH, "-c", clean + 'exec bash -ic "$DUMP"'),
            ".profile under sh": (SH, "-c", 'exec sh -c "$SCRIPT"'),
        }
        for shell, argv in shells.items():
            with self.subTest(shell=shell):
                home, entries = self.entries(self.box.user_shell(*argv, DUMP=DUMP_PATH, SCRIPT=under_sh))
                for directory in (".local/bin", "bin"):
                    self.assertPrependedOnce(home, entries, directory)
                self.assertLocalBinFirst(home, entries)

    def test_login_shell_has_local_bin_ahead_of_home_bin(self):
        self.install_ok(self.box)
        self.assertLocalBinFirst(*self.entries(self.box.user_shell(BASH, "-lc", DUMP_PATH)))

    def test_lookalike_path_entries_do_not_count_as_present(self):
        self.install_ok(self.box)
        lookalikes = 'PATH="$HOME/.local/bin-old:$HOME/bin-old:$HOME/.dotnet/tools2:/opt$HOME/.deno/bin:$PATH"; export PATH; '
        cases = {
            ".bashrc": (lookalikes + 'exec bash -ic "$DUMP"', PATH_DIRS),
            ".profile": (lookalikes + '. "$HOME/.profile"; ' + DUMP_PATH, PATH_DIRS[:1] + HOME_BIN),
        }
        for name, (script, directories) in cases.items():
            home, entries = self.entries(self.box.user_shell(BASH, "-c", script, DUMP=DUMP_PATH))
            for directory in directories:
                with self.subTest(file=name, directory=directory):
                    self.assertPrependedOnce(home, entries, directory)


class UserFilesTest(SandboxTestCase):
    """What the distro's .bashrc loaded has to survive being replaced."""

    def setUp(self):
        super().setUp()
        self.install_ok(self.box)
        self.rc_dir = self.box.home / ".bashrc.d"

    def interactive(self, command):
        result = self.box.user_shell(BASH, "-ic", command)
        self.assertEqual(result.returncode, 0, result.output)
        return result

    def test_bash_aliases_and_bashrc_d_win_over_bashrc_but_not_bashrc_local(self):
        self.box.put(".bash_aliases", b"ORDER+=' aliases'\nalias now='echo from-aliases'\n")
        self.rc_dir.mkdir()
        (self.rc_dir / "one").write_bytes(b"ORDER+=' one'\nalias h='echo from-one'\n")
        (self.rc_dir / "two words.sh").write_bytes(b"ORDER+=' two'\n")
        (self.rc_dir / "subdirectory").mkdir()
        self.box.put(".bashrc.local", b"ORDER+=' local'\n")
        result = self.interactive('now; h; echo "order=$ORDER"')
        lines = result.stdout.splitlines()
        self.assertIn("from-aliases", lines, result.output)
        self.assertIn("from-one", lines, result.output)
        self.assertIn("order= aliases one two local", lines, result.output)
        self.assertNotIn("subdirectory", result.output)

    def test_non_interactive_shell_loads_bashrc_d_once(self):
        self.rc_dir.mkdir()
        (self.rc_dir / "one").write_bytes(b"echo one-loaded\n")
        result = self.box.user_shell(BASH, "-lc", "true")
        self.assertEqual(result.returncode, 0, result.output)
        self.assertEqual(result.stdout.splitlines().count("one-loaded"), 1, result.output)

    def test_login_shell_loads_bashrc_once_with_either_bash_profile(self):
        self.box.put(".bashrc", b"echo bashrc-loaded\n")
        for owner, data in (("repo", self.box.repo(".bash_profile")), ("user", b". ~/.profile\n")):
            with self.subTest(bash_profile=owner):
                self.box.put(".bash_profile", data)
                result = self.box.user_shell(BASH, "-lc", "true")
                self.assertEqual(result.stdout.splitlines().count("bashrc-loaded"), 1, result.output)

    def test_missing_or_empty_bashrc_d_is_not_an_error(self):
        for state in ("missing", "empty"):
            with self.subTest(bashrc_d=state):
                if state == "empty":
                    self.rc_dir.mkdir()
                result = self.interactive("echo ok")
                self.assertNotIn(".bashrc.d", result.output)
                self.assertNotIn(".bash_aliases", result.output)

    def test_non_login_shell_loads_completion(self):
        probe = "test -f /usr/share/bash-completion/bash_completion"
        if self.box.user_shell(BASH, "-c", probe).returncode != 0:
            self.skipTest("this system has no bash-completion")
        result = self.interactive('echo "completion=${BASH_COMPLETION_VERSINFO-none}"')
        self.assertRegex(result.stdout, r"(?m)^completion=\d", result.output)


class ExistingBehaviourTest(SandboxTestCase):
    def test_user_edited_file_is_left_alone_without_force(self):
        self.box.put_skel(".bashrc", b"# distro default\n")
        self.box.put(".bashrc", b"# mine\n")
        result = self.install_ok(self.box)
        self.assertLeftAlone(self.box, ".bashrc", b"# mine\n", result)
        self.assertIn("~/.bashrc differs", result.output)

    def test_missing_skel_directory_leaves_a_differing_file_alone(self):
        self.box.skel.rmdir()
        self.box.put(".bashrc", b"# mine\n")
        result = self.install_ok(self.box)
        self.assertLeftAlone(self.box, ".bashrc", b"# mine\n", result)

    def test_force_backs_up_and_replaces(self):
        self.box.put(".bashrc", b"# mine\n")
        result = self.install_ok(self.box, "--force")
        self.assertReplaced(self.box, ".bashrc", b"# mine\n", result)

    def test_rerun_from_a_directory_with_a_broken_git_link(self):
        self.install_ok(self.box)
        (self.box.home / ".git").write_bytes(b"gitdir: /nowhere/worktrees/x\n")
        script = str(REPO_ROOT / "install.sh").replace("\\", "/")
        result = self.box.user_shell(BASH, "-lc", 'cd "$HOME" && sh "$0"', script)
        self.assertEqual(result.returncode, 0, result.output)
        self.assertIn("Everything was already up to date", result.output)

    def test_rerun_changes_nothing(self):
        self.install_ok(self.box)
        before = self.box.snapshot()
        result = self.install_ok(self.box)
        self.assertEqual(self.box.snapshot(), before, result.output)

    def test_no_prompt_or_winget_when_wezterm_is_on_path(self):
        self.box.fake_uname(WINDOWS_UNAMES[0])
        self.box.logged_fake("winget")
        self.box.fake("wezterm", "exit 0")
        result = self.install_ok(self.box, "--wezterm", stdin=b"y\n")
        self.assertNotIn(PROMPT, result.output)
        self.assertEqual(self.box.calls(), [], result.output)
        self.assertRepoCopy(self.box, ".wezterm.lua", result)

    def test_no_prompt_without_the_wezterm_flag(self):
        self.box.fake_uname(WINDOWS_UNAMES[0])
        self.box.logged_fake("winget")
        result = self.install_ok(self.box)
        self.assertNotIn("(y/n)", result.output)
        self.assertEqual(self.box.calls(), [], result.output)


if __name__ == "__main__":
    unittest.main()
