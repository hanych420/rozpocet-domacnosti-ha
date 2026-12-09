"""Export an offline copy of the old Christmas data for the standalone app."""

from contextlib import closing
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile


def export(data, share):
    source = data / "haneva_christmas.db"
    destination = share / "haneva-christmas-migration"
    if not source.is_file() or destination.exists():
        return

    with tempfile.TemporaryDirectory(dir=share) as temp:
        snapshot = Path(temp) / "snapshot"
        snapshot.mkdir(mode=0o700)
        images = snapshot / "haneva_christmas_images"
        images.mkdir(mode=0o700)
        database = snapshot / source.name
        with closing(sqlite3.connect(source)) as original, closing(sqlite3.connect(database)) as copy:
            original.backup(copy)
            rows = copy.execute("SELECT image_name FROM wishes WHERE image_name != ''")
            for (name,) in rows:
                if re.fullmatch(r"[a-f0-9]{32}\.webp", name):
                    image = data / images.name / name
                    if image.is_file():
                        shutil.copyfile(image, images / name)
        snapshot.rename(destination)


if __name__ == "__main__":
    os.umask(0o077)
    export(Path("/data"), Path("/share"))
