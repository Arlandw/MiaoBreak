#!/usr/bin/env bash
# Run from an environment containing the pinned requirements. Build natively.
set -euo pipefail
cd "$(dirname "$0")"
version=0.5.4
os=$(uname -s)
arch=$(uname -m)
out="${HATSU_OUTPUT:-$PWD/dist/$version}"
work=$(mktemp -d)
mkdir -p "$out"
out=$(cd "$out" && pwd)
opts=()
case "$os" in
    Darwin)
        opts+=(--osx-bundle-identifier com.miaobreak.hatsu.companion)
        ;;
    Linux)
        export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
        ;;
    *) echo "Use build.ps1 on Windows" >&2; exit 1 ;;
esac
python -B -m unittest discover
python -B -m PyInstaller --noconfirm --windowed --onedir --name Hatsu \
    --workpath "$work/build" --specpath "$work" --distpath "$work/dist" \
    --paths "$PWD/../firmware" --paths "$PWD/../firmware/releases/v1.0" \
    --add-data "$PWD/theme.qss:." \
    --add-data "$PWD/../firmware/releases/v1.0:firmware/releases/v1.0" \
    --add-data "$PWD/../firmware/candidates/recovery-radio:firmware/candidates/recovery-radio" \
    --add-data "$PWD/../firmware/releases/v1.1:firmware/releases/v1.1" \
    --add-data "$PWD/../firmware/preflight.py:firmware/releases/v1.0/tools" \
    --add-data "$PWD/../firmware/verify.py:firmware/releases/v1.0/tools" \
    "${opts[@]}" "$PWD/hatsu.py"
base="Hatsu-Companion-$version-$os-$arch"
if [[ "$os" == Darwin ]]; then
    app="$work/dist/Hatsu.app"
    # Keep the bundle version aligned with Companion.
    plist="$app/Contents/Info.plist"
    /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString ${version%%-*}" \
        -c "Add :CFBundleVersion string ${version%%-*}" "$plist"
    codesign --force --sign - "$app"
    "$app/Contents/MacOS/Hatsu" --self-test
    codesign --verify --deep --strict "$app"
    ditto -c -k --keepParent "$app" "$out/$base.zip"
    (cd "$out" && shasum -a 256 "$base.zip" > "$base.zip.sha256")
else
    app="$work/dist/Hatsu"
    install -m 0644 README.md 70-hatsu-companion.rules "$app/"
    "$app/Hatsu" --self-test
    tar -C "$work/dist" -czf "$out/$base.tar.gz" Hatsu
    (cd "$out" && sha256sum "$base.tar.gz" > "$base.tar.gz.sha256")
fi
echo "Verified $out/$base"
python -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "$work"
