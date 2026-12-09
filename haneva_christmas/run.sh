#!/bin/sh
set -eu
umask 077

persist=/sandbox/persist
data="$persist/data"
source=/share/haneva-christmas-migration
# The mount stays root-owned. Only the data subdirectory is writable by the
# web process, and privileged setup never writes inside an existing data tree.
chmod 755 "$persist"
if [ ! -d "$data" ]; then
    stage=$(mktemp -d "$persist/.import.XXXXXXXX")
    mkdir "$stage/haneva_christmas_images"
    if [ -f "$source/haneva_christmas.db" ]; then
        for image in "$source/haneva_christmas_images/"*.webp; do
            [ -f "$image" ] || continue
            cp "$image" "$stage/haneva_christmas_images/"
        done
        cp "$source/haneva_christmas.db" "$stage/haneva_christmas.db"
        echo "Vánoce: původní přání a fotografie byly obnoveny."
    fi
    chown -R 10001:10001 "$stage"
    mv "$stage" "$data"
fi

cd /sandbox
# The public process cannot see the Supervisor environment, /share or /proc.
exec chroot /sandbox /usr/bin/env -i PATH=/usr/bin:/bin PYTHONUTF8=1 \
    HANEVA_CHRISTMAS_DB_PATH=/persist/data/haneva_christmas.db \
    HANEVA_CHRISTMAS_IMAGE_DIR=/persist/data/haneva_christmas_images \
    /usr/bin/python3 /app/server.py
