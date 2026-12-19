# Tableau 操作レコーダー

Tableau Desktop のワークスペース拡張機能と、シート・ブック構造を読み取るローカル補助プログラムです。対象は macOS と Tableau Desktop 2026.3.1 以降です。拡張機能のUIにはTableau Extensions API 1.19.0-pre.10を同梱しています。

## リポジトリ構成

- extension/local.tableau.recorder/ Tableauパッケージ。trex、HTML/CSS、JavaScript、APIライブラリ、manifestを含みます。
- recorder_bridge.py Tableau Desktopの認証済みローカルExternal Client APIから状態を読み取る補助プログラムです。
- Install.command 既存パッケージをバックアップして更新し、Git clone内のペアリングキーと起動ファイルの場所を拡張機能へ設定します。
- Start.command ローカル補助プログラムを手動で起動します。
- tests/ XML構造の分類と、記録対象に含めない値の扱いのユニットテストです。
- build_release.py ペアリングキーを含めず、配布用ZIPを生成します。

## 開発とテスト

依存パッケージの追加は不要です。macOSに同梱されるPython 3を使います。

    /usr/bin/python3 -m unittest discover -s tests -v
    /usr/bin/python3 -m py_compile recorder_bridge.py build_release.py
    zsh -n Install.command Start.command

配布パッケージは次のコマンドで dist/ に作成します。

    /usr/bin/python3 build_release.py

## インストールと起動

Git clone内の Install.command を一度実行します。拡張機能をTableauのリポジトリへ配置し、ペアリングキーはclone内の `runtime/` に保存します。macOSのURLハンドラーや常駐設定は登録しません。記録開始時に補助プログラムが停止中なら、拡張機能が `Start.command` のあるフォルダの場所を表示します。フォルダのパスをコピーし、Finderで `⌘⇧G` を押して貼り付け、`Start.command` を実行してください。拡張機能は起動を検知して自動で記録を始めます。補助プログラムは終了するまで動作します。cloneの場所を移動した場合はInstall.commandを再実行してください。

補助プログラムはローカルで動き、終了するまでプロセスが残ります。CSV・JSON保存は補助プログラムが起動中に Downloads フォルダへ出力します。

通常のTableauリポジトリは ~/Documents/マイ Tableau リポジトリ または ~/Documents/My Tableau Repository です。標準以外の場所では、Install.commandの実行時に TABLEAU_RECORDER_REPOSITORY を設定します。Start.commandはGit clone内の `runtime/recorder.key` を使います。

## 記録対象

フィールド配置、マーク種類とフィールド割り当て、並べ替え、リファレンスラインとバンド、箱ひげ図、ラベル、ツールヒント、総計・小計、色・サイズ・透明度、軸・ヘッダー・タイトル、トレンドライン、予測、注釈、フィルター、パラメーター、計算フィールド、表計算、データソースのフィールド定義、ダッシュボード要素、アクション、シート構成を記録します。記録可能な項目はTableau DesktopがローカルAPIで返す構造に依存します。

ローカル補助プログラムは認証済みの読み取り専用External Client APIから設定を読み取ります。ブックへの書き込みや外部送信は行いません。CSV・JSON保存を押すと、拡張機能の履歴データを Downloads フォルダへ出力します。フィルター選択値、ラベル・ツールヒント本文、計算式、パラメーター値、選択マークの値（1記録につき最大500件）を履歴詳細に記録します。これらは拡張機能のローカル履歴に保存されます。ローカルのHMACは詳細設定の差分検出とエクスポート認証に使います。インストール固有の鍵はGit clone内の `runtime/` に保存し、Gitや配布ZIPには含めません。起動パスはTableauの拡張機能フォルダ内の `pair.js` に保存します。Tableauが読み込む拡張機能ファイルだけはMy Tableau Repositoryへ配置します。

UIでの実機確認済み項目はマークラベル表示、列の総計、ツールヒント編集・表示、並べ替え、リファレンスライン、シートタブの作成・取り消しです。ビュー表示サイズ、実際のフィルター選択値、本文・式の記録、ダッシュボード子シートと選択マークの詳細は今回コードを拡張しましたが、Tableau Desktopでの再確認はまだです。変更の反映には最大で約1.2秒かかる場合があります。Tableau APIやブック文書が公開しない状態、入力途中の変更、観測間隔内に元に戻った操作は取得できないことがあります。ビュー表示サイズはAPI値とブック文書内の既知属性を監視するため、Tableauの保存形式に存在しないFitモードは取得できない場合があります。

## ライセンス

同梱のTableau Extensions APIライブラリのライセンスは extension/local.tableau.recorder/LICENSE.txt を参照してください。
