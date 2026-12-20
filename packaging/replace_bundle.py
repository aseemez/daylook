"""Publish a staged macOS app without removing the live path first."""

import ctypes
import os
from pathlib import Path
import plistlib
import sys


def replace_bundle(staged: Path, target: Path) -> None:
    # Flags from the macOS SDK's sys/stdio.h. EXCL protects a first install
    # against a concurrent install and SWAP keeps an existing path available.
    rename_excl = 0x00000004
    rename_swap = 0x00000002
    flags = rename_excl
    if target.exists() or target.is_symlink():
        if target.is_symlink():
            raise ValueError(f"Refusing to replace a symbolic link at {target}")
        with (target / "Contents/Info.plist").open("rb") as info:
            if plistlib.load(info).get("CFBundleIdentifier") != "com.daylook.app":
                raise ValueError(f"Refusing to replace a different app at {target}")
        flags = rename_swap

    rename = ctypes.CDLL(None, use_errno=True).renamex_np
    rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(os.fsencode(staged), os.fsencode(target), flags) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(target))


if __name__ == "__main__":
    try:
        replace_bundle(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError) as error:
        raise SystemExit(f"Could not install Daylook: {error}") from error
