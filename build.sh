#!/bin/sh
set -eu
cd "$(dirname "$0")"
root=$PWD
out="$root/dist"
mkdir -p "$out"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cargo build --locked --release
binary="${CARGO_TARGET_DIR:-target}/release/skycrawler"
cp "$binary" "$out/skycrawler"
for mod in python node; do cp -R "$mod" "$temp/"; cp LICENSE "$temp/$mod/"; done
mkdir -p "$temp/python/skycrawler/bin" "$temp/node/bin"
cp "$binary" "$temp/python/skycrawler/bin/"
cp "$binary" "$temp/node/bin/"
(cd "$temp/python" && python3 -m build --no-isolation -w -o "$out")
(cd "$temp/node" && node -e 'const p=require("./package.json");p.os=[process.platform];p.cpu=[process.arch];require("fs").writeFileSync("package.json",JSON.stringify(p,null,2))' && npm pack --pack-destination "$out")
if command -v javac >/dev/null; then
  javac --release 17 -encoding UTF-8 -d "$temp/classes" bindings/java/SkyCrawler.java
  jar cf "$out/skycrawler-0.1.0.jar" -C "$temp/classes" . LICENSE
fi
if command -v dotnet >/dev/null; then
  cp -R bindings/dotnet "$temp/dotnet"
  cp LICENSE "$temp/dotnet/"
  dotnet pack "$temp/dotnet/SkyCrawler.csproj" -c Release -o "$out"
fi
