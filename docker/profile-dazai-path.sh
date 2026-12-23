# shellcheck shell=sh
# Installed as /etc/profile.d/dazai.sh. Debian's /etc/profile resets PATH for
# every login shell (`bash -l`, `docker exec <c> bash -l`, ssh, the terminal
# tool's background `bash -lic`), dropping the image's ENV PATH dirs, so bare
# `dazai` exits 127 there. Put them back in the ENV PATH order; dirs a login
# PATH already lists keep their position.
__dazai_dirs="/opt/dazai/.venv/bin /opt/dazai/bin"
# The dazai user's ~/.local/bin (profile wrappers, pip --user, uv tool) lives on
# the dazai-writable data volume: only non-root shells get it, after the venv bin.
[ "$(/usr/bin/id -u)" = 0 ] || __dazai_dirs="/opt/data/.local/bin $__dazai_dirs"
for __dazai_p in $__dazai_dirs; do
    case ":$PATH:" in
        *":$__dazai_p:"*) ;;
        *) PATH="$__dazai_p:$PATH" ;;
    esac
done
unset __dazai_p __dazai_dirs
export PATH
