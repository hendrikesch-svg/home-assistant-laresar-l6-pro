"""Rebuild a local display reference from a trusted pair of original L6 files."""

import argparse
import importlib
import json
import os
import re
import sys
import types
from pathlib import Path
from zipfile import ZipFile


def rebuild(source, dest):
    # Load only the standalone decoder. The HA integration itself is not imported.
    module = types.ModuleType("_nova_decoder")
    module.__path__ = [
        str(Path(__file__).resolve().parent / "custom_components" / "nova_l6_live")
    ]
    sys.modules[module.__name__] = module
    native = importlib.import_module("_nova_decoder.native")
    with ZipFile(source) as z:
        names = z.namelist()
        if len(names) != 2 or not all(
            re.fullmatch(r"[0-9]+-(map|record)\.txt", x) for x in names
        ):
            raise ValueError
        stem = names[0].split("-")[0]
        if set(names) != {stem + "-map.txt", stem + "-record.txt"} or any(
            not 0 < x.file_size <= 4000000 for x in z.infolist()
        ):
            raise ValueError
        data, _ = native.decode(z.read(stem + "-map.txt"), z.read(stem + "-record.txt"))
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument(
        "destination", type=Path, nargs="?", default=Path("nova_l6_reference.json")
    )
    args = parser.parse_args()
    try:
        rebuild(args.archive, args.destination)
    except FileExistsError:
        parser.error("Output exists. Choose a new filename.")
    except Exception:
        parser.error(
            "Cannot convert this archive. Check the original file pair and output path."
        )
    print("Local reference created. Keep it private.")
