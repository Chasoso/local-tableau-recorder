#!/bin/zsh
set -eu
cd "${0:A:h}"
repo="${TABLEAU_RECORDER_REPOSITORY:-$HOME/Documents/マイ Tableau リポジトリ}"
if [[ ! -d "$repo" ]]; then
  repo="$HOME/Documents/My Tableau Repository"
fi
if [[ ! -d "$repo" ]]; then
  echo "Tableau リポジトリが見つかりません。README の手動導入を参照してください。"
  exit 1
fi
id=local.tableau.recorder
package="extension/$id"
target="$repo/Packages/$id"
pair_recorder(){
  umask 077
  local runtime="$PWD/runtime"
  local key="$runtime/recorder.key"
  mkdir -p "$runtime"
  if [[ ! -f "$key" ]]; then
    if [[ -f "$target/recorder.key" ]]; then
      cp "$target/recorder.key" "$key"
    else
      /usr/bin/openssl rand -hex 32 > "$key"
    fi
  fi
  chmod 600 "$key"
  local secret=$(cat "$key")
  [[ "$secret" =~ ^[0-9a-f]{64}$ ]] || exit 1
  local script=$(mktemp "$target/content/pair.XXXXXX")
  /usr/bin/python3 - "$script" "$secret" "$PWD/Start.command" <<'PY'
import json, pathlib, sys
output, secret, command = sys.argv[1:]
values = {
    "recorderKey": secret,
    "recorderStartFolder": str(pathlib.Path(command).parent),
}
pathlib.Path(output).write_text(
    "".join(f"window.{key}={json.dumps(value)};\n" for key, value in values.items()),
    encoding="utf-8",
)
PY
  mv "$script" "$target/content/pair.js"
  echo "ペアリングキーと起動ファイルの場所を設定しました。"
}
remove_legacy_launcher(){
  local installed="$PWD/runtime/Tableau Recorder Launcher.app"
  local info="$installed/Contents/Info.plist"
  [[ -d "$installed" && -f "$info" ]] || return 0
  local bundle_id=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$info" 2>/dev/null || true)
  [[ "$bundle_id" == "local.tableau.recorder.launcher" ]] || return 0
  local registrar="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
  if ! "$registrar" -u "$installed"; then
    echo "旧URLハンドラーを解除できませんでした。$installed"
    return 1
  fi
  rm -rf -- "$installed"
  echo "旧URLハンドラーを解除しました。"
}
if [[ -e "$target" ]]; then
  if [[ -L "$target" || -L "$target/content" || -L "$target/extensions" ]]; then
    echo "更新先を確認できません。"
    exit 1
  fi
  files=()
  for rel in content/app.js content/index.html content/model.js manifest.json extensions/recorder.trex; do
    file="$target/$rel"
    source="$package/$rel"
    if [[ ! -f "$file" || -L "$file" ]]; then
      echo "更新先を確認できません。"
      exit 1
    fi
    if cmp -s "$source" "$file"; then continue; fi
    # Preserve unknown local versions in the backup below instead of blocking
    # an upgrade. Symlinks and non-regular files were rejected above.
    files+=("$rel")
  done
  if (( ${#files[@]} == 0 )); then
    pair_recorder
    remove_legacy_launcher
    echo "起動パスを設定しました。Tableau Desktop を再起動してください。"
    exit 0
  fi
  backup=$(mktemp -d "$repo/RecorderBackup.XXXXXX")
  stage=$(mktemp -d "$repo/RecorderStage.XXXXXX")
  mkdir -p "$backup/content" "$backup/extensions" "$stage/content" "$stage/extensions"
  for rel in "${files[@]}"; do
    cp -p "$target/$rel" "$backup/$rel"
    cmp "$target/$rel" "$backup/$rel"
    cp -p "$package/$rel" "$stage/$rel"
    cmp "$package/$rel" "$stage/$rel"
  done
  for rel in "${files[@]}"; do
    mv "$stage/$rel" "$target/$rel"
    cmp "$package/$rel" "$target/$rel"
  done
  rm -r "$stage"
  pair_recorder
  remove_legacy_launcher
  echo "更新しました。旧版の保存先　$backup"
  echo "Tableau Desktop を再起動してください。"
  exit 0
fi
mkdir -p "$repo/Packages"
mkdir "$target"
ditto "$package" "$target"
diff -qr "$package" "$target"
pair_recorder
remove_legacy_launcher
echo "導入先　$target"
echo "作業を保存して Tableau Desktop を再起動し、ツールバーの「操作レコーダー」を開いてください。"
