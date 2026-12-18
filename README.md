ABC Bash
================================

My personal bash and readline setup for Linux, WSL and Git Bash on
Windows, plus an optional WezTerm config.

---

# What's included

| Repo file      | Installed as     | What it does                                                                 |
| -------------- | ---------------- | ---------------------------------------------------------------------------- |
| `.bashrc`      | `~/.bashrc`      | History, a git-aware prompt, aliases and small helpers (see below). Loads tab completion, `~/.bash_aliases` and the files in `~/.bashrc.d/`. Adds `~/.local/bin`, `~/bin`, `~/.dotnet/tools` and `~/.deno/bin` to `PATH` |
| `.bash_profile`| `~/.bash_profile`| Login shells: sources `~/.profile`, then `~/.bashrc`                         |
| `.profile`     | `~/.profile`     | Adds the same directories as `.bashrc`, plus `~/usr/bin`, to `PATH`, and `~/usr/lib` to the library search paths. If you keep your own `~/.bash_profile`, it loads `~/.bashrc` too |
| `inputrc`      | `~/.inputrc`     | Readline: no bell, case-insensitive completion, arrow-key history search     |
| `.wezterm.lua` | `~/.wezterm.lua` | Optional WezTerm config (Windows and Linux); opens Git Bash on Windows       |

The `.bashrc` commands worth knowing:

| Command                       | Effect                                                                 |
| ----------------------------- | ---------------------------------------------------------------------- |
| `cr`                          | Review a branch before merging: its commits and a diffstat against the remote default branch |
| `cdup [N]`                    | Go up N directories (default 1) and list the result                    |
| `mkcd`, `cpop`, `mvpop`       | Make a directory, copy, or move, then `cd` into the destination        |
| `sbrc`, `ebrc`                | Reload or edit `~/.bashrc`                                             |
| `cld`, `cldume`, `cldanger`   | Claude Code. `cldume` (resume) and `cldanger` skip its permission prompts |

---

# Requirements

Bash and git, which draws the branch in the prompt. The rest is optional:

- **vim**, the default `EDITOR` ([abc-vim](https://github.com/aaronbcarlisle/abc-vim) sets it up).
- **[Claude Code](https://code.claude.com/docs/en/setup)** for the `cld` aliases
  ([abc-claude](https://github.com/aaronbcarlisle/abc-claude) holds its settings).
- **[WezTerm](https://wezterm.org/installation.html)** for `.wezterm.lua`. If it's missing,
  `--wezterm` offers to install it with winget on Windows, and prints the download page elsewhere.

On Windows, [Git for Windows](https://gitforwindows.org) brings bash, git and vim.

---

# Install

Run these in a Unix shell: Linux, WSL, or Git Bash on Windows, including Git
Bash inside WezTerm.

On Linux or WSL, first install what a bare system lacks. Debian or Ubuntu:

```bash
sudo apt update && sudo apt install -y git curl
```

Fedora:

```bash
sudo dnf install -y git
```

Then clone and install:

```bash
git clone https://github.com/aaronbcarlisle/abc-bash.git ~/abc-bash
sh ~/abc-bash/install.sh
```

To install the WezTerm config as well:

```bash
sh ~/abc-bash/install.sh --wezterm
```

The installer copies the files above into your home directory. It's safe to
re-run:

- A file that doesn't exist yet is installed.
- A file that already matches the repo is skipped.
- A file that is still your distro's default (identical to the one in
  `/etc/skel`) is backed up and replaced.
- Any other file that differs from the repo is **left alone**, and the installer
  tells you which ones it skipped.

Open a new terminal (or `source ~/.bashrc`) afterwards.

## Options

| Option      | Effect                                                                                                     |
| ----------- | ---------------------------------------------------------------------------------------------------------- |
| `--force`, `-f` | Replace files that differ from the repo. Each one is first moved to `<file>.bak.<yyyyMMddHHmmss>`, so nothing is lost. |
| `--wezterm` | Also install `.wezterm.lua`, and offer to install WezTerm if it's missing.                                 |
| `--help`, `-h`  | Show usage.                                                                                                |

For example, to take over an existing setup and keep backups of the old files:

```bash
sh ~/abc-bash/install.sh --force
```

The installer lists every backup it made. Compare them with the new files
(`diff ~/.bashrc.bak.<stamp> ~/.bashrc`) and delete them when you're done.

## Updating

```bash
git -C ~/abc-bash pull --ff-only
sh ~/abc-bash/install.sh --force
```

`--force` is needed here because the installed files are copies: once the repo
changes, they differ from it. Without it, the installer only reports which files
are out of date. Add `--wezterm` if you installed the WezTerm config: without it,
`~/.wezterm.lua` isn't updated.

## Notes

- **Windows:** run the installer from Git Bash. The WezTerm config starts Git
  Bash as a login shell, so `~/.bash_profile` and `~/.bashrc` both load. It finds
  Git installed for all users or just for you. If the installer installed WezTerm,
  start it from a new terminal: the one you ran the installer in doesn't see it yet.
- **Machine-specific changes:** put them in `~/.bashrc.local`, which `.bashrc`
  sources last and the installer never touches. Create it yourself when you need it. The installer also won't
  overwrite a file you've edited unless you pass `--force`.

---

# Contributions
- [Bash Profile dot Files from Stefaan Lippens](https://www.stefaanlippens.net/my_bashrc_aliases_profile_and_other_stuff/)

---

# License

MIT, see [LICENSE](LICENSE), except for `.profile`. `.profile` is adapted from Stefaan Lippens' post credited above, which is © Stefaan Lippens, all rights reserved, so the MIT license doesn't cover it.
