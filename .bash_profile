# .bash_profile
# bash login shells read this file instead of ~/.profile, so source both here:
# ~/.profile for the PATH and library settings, ~/.bashrc for everything else

__bash_profile=1   # stops ~/.profile from loading ~/.bashrc a second time
if [ -f ~/.profile ]; then
    . ~/.profile
fi
unset __bash_profile

# Get the aliases and functions
if [ -f ~/.bashrc ]; then
    . ~/.bashrc
fi
