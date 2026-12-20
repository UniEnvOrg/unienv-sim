#!/usr/bin/env python3
"""Run a headless OVRTX command with one physical NVIDIA GPU (Linux, Landlock).

A device selection aid, not a sandbox. See docs/backends/isaac-lab.md.
"""
import argparse
import ctypes
import os
from pathlib import Path
import re
import struct
import sys


# Linux UAPI <linux/landlock.h>, <linux/prctl.h> and x86-64 syscall numbers.
CREATE_RULESET, ADD_RULE, RESTRICT_SELF = 444, 445, 446
PATH_BENEATH = 1
VERSION = 1
PR_SET_NO_NEW_PRIVS = 38
FILE_ACCESS = (1 << 1) | (1 << 2)  # WRITE_FILE | READ_FILE
REFER = 1 << 13


def gpu_node(uuid):
    # The NVIDIA device minor is not necessarily the nvidia-smi index.
    for info in Path('/proc/driver/nvidia/gpus').glob('*/information'):
        fields = dict(line.split(':', 1) for line in info.read_text().splitlines() if ':' in line)
        if fields.get('GPU UUID', '').strip() == uuid:
            node = Path(f"/dev/nvidia{int(fields['Device Minor'])}")
            if node.is_char_device():
                return node
    raise SystemExit(f'No NVIDIA device node found for physical GPU UUID {uuid!r}')


def checked(result):
    if result < 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    return result


def restrict_gpu(node):
    libc = ctypes.CDLL(None, use_errno=True)
    abi = checked(libc.syscall(CREATE_RULESET, None, 0, VERSION))
    # Landlock otherwise denies cross-directory renames (e.g. USD export
    # cache publication) even if the ruleset only handles file opens.
    access = FILE_ACCESS | (REFER if abi >= 2 else 0)
    if abi < 2:
        print('Landlock ABI 1 blocks cross-directory renames; USD exports may fail', file=sys.stderr)
    ruleset = checked(libc.syscall(CREATE_RULESET, struct.pack('Q', access), 8, 0))
    try:
        # Landlock grants access recursively, with no subtractive rules.
        # Grant each child except /dev, then each child of /dev except
        # unselected NVIDIA GPUs. Symlinks use their target's permissions.
        for root in (Path('/'), Path('/dev')):
            for path in root.iterdir():
                if path.is_symlink() or path == Path('/dev'):
                    continue
                if path != node and re.fullmatch(r'/dev/nvidia\d+', str(path)):
                    continue
                fd = os.open(path, os.O_PATH | os.O_NOFOLLOW)
                try:
                    rights = access if path.is_dir() else FILE_ACCESS
                    rule = struct.pack('=Qi', rights, fd)  # packed landlock_path_beneath_attr
                    checked(libc.syscall(ADD_RULE, ruleset, PATH_BENEATH, rule, 0))
                finally:
                    os.close(fd)
        checked(libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
        checked(libc.syscall(RESTRICT_SELF, ruleset, 0))
    finally:
        os.close(ruleset)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('uuid', help='Full physical GPU UUID from nvidia-smi')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.command:
        parser.error('a command is required')
    if sys.platform != 'linux' or os.uname().machine != 'x86_64':
        parser.error('requires Linux x86-64 with Landlock enabled')
    node = gpu_node(args.uuid)
    try:
        restrict_gpu(node)
    except OSError as exc:
        raise SystemExit(f'Landlock setup failed: {exc}') from exc
    os.environ['CUDA_VISIBLE_DEVICES'] = args.uuid
    os.execvp(args.command[0], args.command)


if __name__ == '__main__':
    main()
