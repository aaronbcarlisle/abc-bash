#!/usr/bin/env sh
# ============================================================================
# ABC Bash - installer for Linux, WSL and Git Bash on Windows
#
# Usage (from a clone):
#   git clone https://github.com/aaronbcarlisle/abc-bash.git ~/abc-bash
#   sh ~/abc-bash/install.sh [--force] [--wezterm] [--help]
#
# Copies the dotfiles from this checkout into $HOME:
#   .bashrc .bash_profile .profile, and inputrc as .inputrc
#   (.wezterm.lua too with --wezterm, which also offers to install WezTerm)
#
# Idempotent and safe to re-run. A file already identical to the repo copy is
# skipped. A file that differs is left alone unless you pass --force or it is
# an unedited distro default from /etc/skel. A replaced file is first moved to
# <file>.bak.<yyyyMMddHHmmss>.
# ============================================================================

set -eu

STAMP=$(date +%Y%m%d%H%M%S)
SKEL=${ABC_BASH_SKEL:-/etc/skel}   # overridable for the tests
FORCE=0
WEZTERM=0
INSTALLED=0
SKIPPED=0
BACKUPS=""
NL='
'

# --- pretty logging ---------------------------------------------------------
info() { printf '\033[0;32m[abc-bash]\033[0m %s\n' "$1"; }
warn() { printf '\033[0;33m[abc-bash]\033[0m %s\n' "$1" >&2; }
err()  { printf '\033[0;31m[abc-bash]\033[0m %s\n' "$1" >&2; }
die()  { err "$1"; exit 1; }

# --- arguments --------------------------------------------------------------
usage() {
    printf 'Usage: sh install.sh [--force] [--wezterm] [--help]\n'
    printf '  --force    (-f) replace files that differ, backing each up to <file>.bak.<stamp> first\n'
    printf '  --wezterm  also install .wezterm.lua, and offer WezTerm if it is missing\n'
    printf '  --help     (-h) show this help\n'
}
for arg in "$@"; do
    case "$arg" in
        --force|-f) FORCE=1 ;;
        --wezterm) WEZTERM=1 ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; die "Unknown option: $arg" ;;
    esac
done

# --- find the source --------------------------------------------------------
SRC=$(CDPATH='' cd -- "$(dirname -- "$0")" 2>/dev/null && pwd -P) || SRC=""
if [ -z "$SRC" ] || [ ! -f "$SRC/.bashrc" ] || [ ! -f "$SRC/inputrc" ]; then
    die "Run install.sh from an abc-bash checkout: git clone https://github.com/aaronbcarlisle/abc-bash.git ~/abc-bash && sh ~/abc-bash/install.sh"
fi
[ -n "${HOME:-}" ] && [ -d "$HOME" ] || die "\$HOME is not set to a directory."
info "Installing from $SRC into $HOME."

# hash_of FILE - compare files by hash with git, not cmp, which a minimal Fedora lacks;
# --stdin hashes the raw bytes, with no line-ending conversion. -C / because git fails in a
# directory whose .git is broken, such as a Windows worktree seen from WSL.
hash_of() { git -C / hash-object --stdin < "$1"; }

# install_file SRC_NAME DEST_NAME - copy $SRC/SRC_NAME to $HOME/DEST_NAME.
install_file() {
    from="$SRC/$1"
    to="$HOME/$2"
    if [ ! -e "$to" ] && [ ! -L "$to" ]; then
        cp "$from" "$to"
        info "Installed ~/$2"
        INSTALLED=$((INSTALLED + 1))
        return 0
    fi
    replace=$FORCE
    if [ -f "$to" ]; then
        # the assignments let set -e stop on a git failure instead of matching two empty hashes
        have=$(hash_of "$to")
        want=$(hash_of "$from")
        if [ "$have" = "$want" ]; then
            info "~/$2 is up to date."
            return 0
        fi
        # an untouched distro default holds nothing of the user's
        if [ -f "$SKEL/$2" ]; then
            stock=$(hash_of "$SKEL/$2")
            if [ "$have" = "$stock" ]; then
                replace=1
            fi
        fi
    fi
    if [ "$replace" != 1 ]; then
        warn "~/$2 differs from the repo - leaving it alone (re-run with --force to back it up and replace it)."
        SKIPPED=$((SKIPPED + 1))
        return 0
    fi
    if [ -d "$to" ] && [ ! -L "$to" ]; then
        warn "~/$2 is a directory - leaving it alone even with --force."
        SKIPPED=$((SKIPPED + 1))
        return 0
    fi
    backup="$to.bak.$STAMP"
    mv "$to" "$backup"
    BACKUPS="$BACKUPS$backup$NL"
    cp "$from" "$to"
    info "Replaced ~/$2 (old copy at $backup)"
    INSTALLED=$((INSTALLED + 1))
}

# offer NAME COMMAND... - ask, then run COMMAND to install NAME; yes is the default.
offer() {
    name=$1
    shift
    printf 'Install %s? (y/n) [y] ' "$name"
    reply=''             # bash leaves it unset when stdin is closed, which set -u rejects
    read -r reply || :   # end of input leaves the reply empty, or holding an unterminated line
    cr=$(printf '\r')    # a piped Windows Enter arrives as CR LF
    case "$reply" in
        ''|"$cr"|[Yy]*) "$@" < /dev/null || warn "Installing $name failed. To install it yourself: $*" ;;
    esac
}

install_file .bashrc .bashrc
install_file .bash_profile .bash_profile
install_file .profile .profile
install_file inputrc .inputrc
if [ "$WEZTERM" = 1 ]; then
    install_file .wezterm.lua .wezterm.lua
    if ! command -v wezterm >/dev/null 2>&1; then
        case "$(uname -s)" in
            MINGW*|MSYS*|CYGWIN*)
                offer WezTerm winget install --id wez.wezterm -e --source winget \
                    --accept-package-agreements --accept-source-agreements ;;
            *) info "WezTerm is not installed. See https://wezterm.org/installation.html" ;;
        esac
    fi
fi

# --- summary ----------------------------------------------------------------
if [ -n "$BACKUPS" ]; then
    info "Backed up the files that were replaced (compare them, then delete the backups):"
    printf '%s' "$BACKUPS" | sed 's/^/    /'
fi
if [ "$SKIPPED" -gt 0 ]; then
    warn "Skipped $SKIPPED file(s) that differ from the repo. Re-run with --force to replace them."
fi
if [ "$INSTALLED" -gt 0 ]; then
    info "Done. Open a new terminal (or run: source ~/.bashrc) to pick up the changes."
elif [ "$SKIPPED" -eq 0 ]; then
    info "Done. Everything was already up to date."
fi
