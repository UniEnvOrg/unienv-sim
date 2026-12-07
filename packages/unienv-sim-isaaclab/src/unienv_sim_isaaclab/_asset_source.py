"""Normalize selection metadata at the Isaac asset boundary."""

def is_authored(handle, source):
    """Distinguish verbatim USD from a generated physics export.

    Local and hosted asset handles expose selection metadata in different forms.
    Normalize that at the adapter boundary until both expose a common native flag.
    """
    if (native := getattr(handle, "native", None)) is not None:
        return native
    choice = getattr(handle, "provenance", None)
    if choice is not None and choice.native:
        return True
    if (getattr(handle, "selection", None) or {}).get("native", False):
        return True
    path = getattr(handle, "source_path", None)
    return path is not None and str(path) == source
