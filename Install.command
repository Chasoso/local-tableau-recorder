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
    hash=$(shasum -a 256 "$file" | cut -d ' ' -f 1)
    case "$rel:$hash" in
      content/app.js:613e168a89b31e9f7950ca40a687a7fe3bbe5c4bed855c1c4a5bf8ee35bd6c9a|content/model.js:5edd8578ca3a564e3575a6ce63fbaa8ddc8777bc6c01a96f81cbfa869083ed69|manifest.json:3aad409152939a386a85724215538b0a1193e8bfe718d74263fef62d5b37c31c|extensions/recorder.trex:f248469da46a88b3c40ec13740109d25c8c33649215f09f23e88f925cdd95d6a) ;;
      content/app.js:d033101464314bd0c1cb00f3a1d9296a90bbde5f533b01510f70ce8689f95a5b|content/index.html:80e560e8388b639b8806954f83e5b2f452a33efaa1f10054598e31431254c4af|content/app.js:ceb16c07b5102b84e23c283bf1468f701a0de87d2f6b2aa9f913df70b838f9a5|content/index.html:e0d3c864dd3bc275427285886f3a41ccb725b390778532ccbb5f843154b76ecd|content/app.js:ba7057e37ab3906eb2e7ad389c53fc968d200121a7f47374ed9c8e9fd593e6c2|content/app.js:39873bd125958590ce67c077db00581d5149158f0967b669237a19ced068de90|content/app.js:688318a18c4f1bbb35fc24c15f171e0038c4767dd32a8118fb3ab986c026e621|content/index.html:2cbdf8188ac8b447c10187c435132ae730c7d34980da146d37021d7d7bee392e|content/model.js:f4892f60234643815f1048ce9370b60ed34f6cba9ebf8ac4f4fc585e20143e05|manifest.json:6be337c3cfb9022c7ceef76818d9d8a6f69d1408982e3a75ab944b716c8d7f65|extensions/recorder.trex:639451870beae00318261dc3ce8a60b1e3315e861c88836143dfd93465d91416|content/app.js:9683c0277f197c76548263f788393271007e69cf57af173260cbe5d2879c9f02|content/index.html:15d12a3b5fd5057549b4cb0d00ab8eb112f6ae1157838fd3de8a83425ff1ce67|manifest.json:76272a0d7c7eb92ac0a3808577d4639a874e79b85df6dfb8908098c9c3272fcd|extensions/recorder.trex:d950432dad10f6821c973f770b4fd2810d5834ffd4fd823916bb7e2409606cd6|content/app.js:b0b7b7861b76f30d3ac4a33c1586f1e664b81da3de3b91da14a97a69c31a1ac8|content/index.html:9781b4445e3e871b89e6c0ef34c6f1e07e30df3a18460af585e2d70e5b951cfb|manifest.json:5e08c2edd4b7618593d20028d679df44d18ce1d8020309ebc193ad5f6f9f090f|extensions/recorder.trex:3df3935dea524a869ff95ac7ecf252bfd2244c6bf040fda3e8b4eeef9d8841f2) ;;
      *) echo "旧版と異なるため更新を中止しました。$rel"; exit 1 ;;
    esac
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
