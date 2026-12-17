# ${VAR:+$VAR:} adds the separator only when VAR is already set, so an unset
# variable doesn't leave an empty entry (which means "current directory").

# The distro file this one replaces added ~/bin and ~/.local/bin, so keep doing
# that. Each is prepended, so ~/.local/bin ends up in front.
for __dir in "$HOME/bin" "$HOME/.local/bin"; do
    case ":$PATH:" in
        *":$__dir:"*) ;;
        *) PATH=$__dir${PATH:+:$PATH} ;;
    esac
done
unset __dir

# Add some more custom software to PATH.
PATH=${PATH:+$PATH:}$HOME/usr/bin
export PATH

# Make sure pkg-config can find self-compiled software
# and libraries (installed to ~/usr)
PKG_CONFIG_PATH=${PKG_CONFIG_PATH:+$PKG_CONFIG_PATH:}$HOME/usr/lib/pkgconfig
export PKG_CONFIG_PATH

# Add custom compiled libraries to library search path.
LD_LIBRARY_PATH=${LD_LIBRARY_PATH:+$LD_LIBRARY_PATH:}$HOME/usr/lib
export LD_LIBRARY_PATH

# Add custom compiled libraries to library run path.
LD_RUN_PATH=${LD_RUN_PATH:+$LD_RUN_PATH:}$HOME/usr/lib
export LD_RUN_PATH
