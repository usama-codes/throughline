#!/bin/sh
# Collect what the demo's API needs, and nothing else, in a new folder. Usage: demo/build.sh <snapshot.db> <folder>
set -eu
snapshot=$1
here=$(cd "$(dirname "$0")" && pwd)
build=$2
mkdir -p "$build/throughline"
cp "$here/index.py" "$here/requirements.txt" "$build/"
cp "$snapshot" "$build/snapshot.db"
for module in __init__ api ai answer question snapshot; do
  cp "$here/../throughline/$module.py" "$build/throughline/"
done
du -sh "$build"
