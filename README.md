# Tableau 操作レコーダー

Tableau Desktop のワークスペース拡張機能と、シート・ブック構造を読み取るローカル補助プログラムです。macOS と Windows の Tableau Desktop 2026.3.1 以降で動作します。拡張機能のUIにはTableau Extensions API 1.19.0-pre.10を同梱しています。Tableauのタイトルバーに追加される時計アイコンから、コンパクトなストップウォッチを表示できます。タイトルバーへの登録ができない環境では、パネル見出しに表示します。補助プログラム起動中は計測状態をリポジトリ内に保存し、Tableau再起動後も復元します。タイマーは操作履歴には含まれません。

## リポジトリ構成

- extension/local.tableau.recorder/ Tableauパッケージ。trex、HTML/CSS、JavaScript、APIライブラリ、manifestを含みます。
- recorder_bridge.py Tableau Desktopの認証済みローカルExternal Client APIから状態を読み取る補助プログラムです。
- Install.command / Install.cmd Tableauリポジトリへ拡張機能を配置し、Git clone内のペアリングキーと起動ファイルの場所を拡張機能へ設定します。既存パッケージは更新前にバックアップします。
- Start.command / Start.cmd ローカル補助プログラムを手動で起動します。
- tests/ XML構造の分類と、記録対象に含めない値の扱いのユニットテストです。
- build_release.py ペアリングキーを含めず、配布用ZIPを生成します。

## 開発とテスト

依存パッケージの追加は不要です。Python 3を使います。Windowsでは `py -3`、macOSでは `python3` を実行します。

    py -3 -m unittest discover -s tests -v
    py -3 -m py_compile recorder_bridge.py build_release.py

macOSでは上記コマンドの `py -3` を `python3` に置き換えます。次の構文確認もできます。

JavaScript の回帰テストは Node.js の組み込み `assert` を使います。

    node tests/test_setting_changes.js
    node tests/test_stopwatch.js
    node tests/test_title_bar.js

    zsh -n Install.command Start.command

配布パッケージは次のコマンドで dist/ に作成します。Windows用のインストーラーと起動ファイルも含みます。

    py -3 build_release.py

macOSでは `python3 build_release.py` を実行します。

## インストールと起動

### Windows

1. Git clone内の `Install.cmd` を実行します。管理者権限は不要です。インストーラーは `Documents\My Tableau Repository`（または `マイ Tableau リポジトリ`）の `Packages\local.tableau.recorder` に拡張機能を配置し、既存パッケージがあれば更新前にバックアップします。
2. Tableau Desktopを再起動し、ツールバーまたは「拡張機能」メニューから「操作レコーダー」を開きます。
3. 記録開始時に補助プログラムが停止中なら、拡張機能が `Start.cmd` のあるフォルダを表示します。表示されたフォルダで `Start.cmd` を実行してください。拡張機能は起動を検知して自動で記録を始めます。補助プログラムはコンソールを閉じるまで動作します。

WindowsではPython 3をインストールし、`py` ランチャーまたは `python` をPATHから実行できる状態にしてください。Tableauの既定以外のリポジトリを使う場合は、`TABLEAU_RECORDER_REPOSITORY` にリポジトリフォルダを指定してから `Install.cmd` を実行します。例: PowerShellで `$env:TABLEAU_RECORDER_REPOSITORY = 'D:\Tableau Repository'` を設定し、`Install.cmd` を実行します。

### macOS

Git clone内の `Install.command` を一度実行します。拡張機能をTableauのリポジトリへ配置し、ペアリングキーはclone内の `runtime/` に保存します。記録開始時に補助プログラムが停止中なら、拡張機能が `Start.command` のあるフォルダの場所を表示します。フォルダのパスをコピーし、Finderで `⌘⇧G` を押して貼り付け、`Start.command` を実行してください。拡張機能は起動を検知して自動で記録を始めます。補助プログラムは終了するまで動作します。

Git cloneの場所を移動した場合や拡張機能を更新した場合は、各OSのInstallファイルを再実行してください。補助プログラムはローカルで動き、終了するまでプロセスが残ります。CSV・JSON保存は補助プログラムが起動中にDownloadsフォルダへ出力します。

Tableauの認証済みExternal Client APIのセッション検出先は、Windowsでは `%LOCALAPPDATA%\Tableau\Tableau\ExternalApi`、macOSでは `~/Library/Application Support/Tableau/Tableau/ExternalApi` です。StartファイルはGit clone内の `runtime/recorder.key` を使います。Windowsではこのキーのファイルアクセスを実行ユーザーに限定します。

## 記録対象

フィールド配置、マーク種類とフィールド割り当て、並べ替え、リファレンスラインとバンド、箱ひげ図、ラベル、ツールヒント、総計・小計、色・サイズ・透明度、軸・ヘッダー・タイトル、トレンドライン、予測、注釈、フィルター、パラメーター、計算フィールド、表計算、データソースのフィールド定義、ダッシュボード要素、アクション、シート構成を記録します。記録可能な項目はTableau DesktopがローカルAPIで返す構造に依存します。

ローカル補助プログラムは認証済みの読み取り専用External Client APIから設定を読み取ります。ブックへの書き込みや外部送信は行いません。CSV・JSON保存を押すと、拡張機能の履歴データを Downloads フォルダへ出力します。フィルター選択値、ラベル・ツールヒント本文、計算式、パラメーター値、選択マークの値（1記録につき最大500件）を履歴詳細に記録します。これらは拡張機能のローカル履歴に保存されます。ローカルのHMACは詳細設定の差分検出とエクスポート認証に使います。インストール固有の鍵はGit clone内の `runtime/` に保存し、Gitや配布ZIPには含めません。起動パスはTableauの拡張機能フォルダ内の `pair.js` に保存します。Tableauが読み込む拡張機能ファイルだけはMy Tableau Repositoryへ配置します。

UIでの実機確認済み項目はマークラベル表示、列の総計、ツールヒント編集・表示、並べ替え、リファレンスライン、シートタブの作成・取り消しです。ビュー表示サイズ、実際のフィルター選択値、本文・式の記録、ダッシュボード子シートと選択マークの詳細は今回コードを拡張しましたが、Tableau Desktopでの再確認はまだです。変更の反映には最大で約1.2秒かかる場合があります。Tableau APIやブック文書が公開しない状態、入力途中の変更、観測間隔内に元に戻った操作は取得できないことがあります。ビュー表示サイズはAPI値とブック文書内の既知属性を監視するため、Tableauの保存形式に存在しないFitモードは取得できない場合があります。

WindowsではTableau Desktop 2026.3で拡張機能の読み込み、パネル表示、`Start.cmd`からの接続、記録の開始・停止、詳細設定の取得、JSON保存を実機確認しました。内容のあるブックでの編集操作の記録は今回のWindows確認対象に含めていません。

## ライセンス

同梱のTableau Extensions APIライブラリのライセンスは extension/local.tableau.recorder/LICENSE.txt を参照してください。
