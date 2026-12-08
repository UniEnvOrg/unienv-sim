"""One-shot local Blender worker for disk-backed recording exports."""

if __name__ == '__main__':
    import sys

    from .export import _worker

    _worker(*sys.argv[1:])
