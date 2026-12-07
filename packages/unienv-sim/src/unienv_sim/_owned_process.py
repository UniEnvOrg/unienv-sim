"""Internal Linux child guard, armed in the child before importing native code."""
import ctypes
import os
import signal
import sys
from threading import Thread


def _arm(parent):
    # Do not run Python in Popen(preexec_fn=...): the parent may have threads.
    # Arm the kernel guard here, then close the fork-to-prctl race explicitly.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0:  # PR_SET_PDEATHSIG
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_PDEATHSIG)")
    if os.getppid() != parent:
        os.kill(os.getpid(), signal.SIGKILL)


def _watch_parent():
    # Raw descriptor: a daemon blocked in BufferedReader can abort Python
    # during a successful worker shutdown while the parent still owns the pipe.
    os.read(0, 1)
    if os.name == "posix":
        os.killpg(os.getpgrp(), signal.SIGKILL)
    else:
        os._exit(1)


def arm_host():
    parent = os.environ.pop("UNIENV_SIM_OWNED_HOST_PARENT", None)
    if sys.platform == "linux" and parent is not None and int(parent) != os.getpid():
        _arm(int(parent))
    Thread(target=_watch_parent, daemon=True).start()


def arm_worker(parent):
    if sys.platform == "linux":
        _arm(parent)
    else:
        Thread(target=_watch_parent, daemon=True).start()


if __name__ == "__main__":
    # For named environments on Linux, guard both the launcher and the final
    # host. The launcher may spawn Python rather than exec it.
    _arm(int(sys.argv[1]))
    os.environ["UNIENV_SIM_OWNED_HOST_PARENT"] = str(os.getpid())
    os.execvp(sys.argv[2], sys.argv[2:])
