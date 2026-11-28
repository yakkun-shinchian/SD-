# ChatGPT の会話を Obsidian に取り込む

2026年9月1日 00:00（日本時間）以降の発言を、質問・回答に分けて保存します。8月に始まった会話でも、9月に続きがあればその部分が入ります。回答に付く「元の質問」から、前日の質問にも戻れます。

## 最初に用意するもの

1. ChatGPT にログインし、プロフィールの「設定」→「データコントロール」→「データをエクスポート」からリクエストを確定します。届いた案内から ZIP をダウンロードします。設定から請求した場合、到着まで最大7日、ダウンロードリンクは受信後24時間有効です。[OpenAI 公式の取得手順](https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data)
2. ZIP は個人用のダウンロードフォルダなどに置きます。以下の例では名前を `chatgpt-export.zip` とします。展開した場合は `conversations.json` または `conversations-000.json` などを含むフォルダを指定できます。
3. Python 3.9 以降と、普段の Obsidian 保管庫を用意します。日報を再生成する場合は PR #43 と同じ Node.js が必要です。以下のコマンドは追加プログラムを含む SD- のリポジトリ直下で実行します。保管庫のパスを自分の環境に合わせてください。外部パッケージや API キーは不要です。

## Mac mini（ターミナル）

```bash
export OBSIDIAN_VAULT="$HOME/Documents/ObsidianVault"
python3 tools/obsidian-chatgpt.py --export "$HOME/Downloads/chatgpt-export.zip" --dry-run
python3 tools/obsidian-chatgpt.py --export "$HOME/Downloads/chatgpt-export.zip"
```

## Windows（PowerShell）

```powershell
$env:OBSIDIAN_VAULT = "$env:USERPROFILE\Documents\ObsidianVault"
py -3 -X utf8 tools\obsidian-chatgpt.py --export "$env:USERPROFILE\Downloads\chatgpt-export.zip" --dry-run
py -3 -X utf8 tools\obsidian-chatgpt.py --export "$env:USERPROFILE\Downloads\chatgpt-export.zip"
```

Python を `python` コマンドで起動する Windows 環境では `py -3` を `python` に置き換えます。プレビューは保管庫への書き込みを行わず、対象発言と添付照合の件数を表示します。本実行で表示する「対象発言」も、今回のエクスポートに含まれる対象数です。再実行時の新規追加数とは異なります。

## Obsidian で開く場所

まず **NurseTube → ChatGPT → 索引** を開きます。

| 場所 | 内容 |
|---|---|
| ChatGPT/日付別/ChatGPT-YYYY-MM-DD.md | 発言時刻、会話タイトル、質問・回答、対応するローカル画像・動画 |
| ChatGPT/分野別/ | 看護学習、医療教材制作、AI・プログラミング、その他の相談の4索引。それぞれ、その日の該当会話へ移動できます |
| ChatGPT/添付/ | 会話から特定できた原本。ハッシュ名で重複を防ぎ、再圧縮や縮小を行いません |
| ChatGPT/.import.sqlite3 | 増分取り込みのためのローカル履歴。保管庫のバックアップに含めてください |

既存の日報がある日は、会話ノートの「同日の制作日報」と、日報のバックリンクから行き来できます。日報を通常どおり生成すると、本文にも「この日の ChatGPT の質問・回答」が付きます。ChatGPT でだけやり取りした日も対象です。例として、特定の日報を生成するコマンドを示します。

```sh
node tools/obsidian-daily.mjs --date 2026-10-01
```

## 追加の素材を対応付ける

Git に入れていないイラストや動画も、保管場所を `--media-dir` で指定できます。複数のフォルダを指定できます。次は Windows の例です。

```powershell
py -3 -X utf8 tools\obsidian-chatgpt.py --export "$env:USERPROFILE\Downloads\chatgpt-export.zip" --media-dir "C:\YAKUBON_STUDIO\output"
```

会話内の添付 ID、ファイルパス、ファイル名を手がかりに、エクスポートと指定フォルダの中だけを照合します。元の場所を特定できない参照は「添付未収録」と表示します。同名候補が複数ある場合もこの扱いです。原本を用意して同じエクスポートをもう一度取り込むとリンクが補完されます。日時やテーマの近さだけで素材を結び付けることはありません。画像や動画のプレビュー可否は、各端末の Obsidian が対応する形式によります。

## 再取り込み・記録範囲

- 同じ ZIP や期間が重なる ZIP は同じコマンドで追加できます。会話 ID と発言 ID の組み合わせで照合し、部分エクスポートに含まれない過去の発言も保持します。同じ発言の更新時刻が判別できる場合は新しい内容を優先します。
- 質問文と会話タイトルのキーワードを使ってローカルで分類し、回答には対応する質問の分野を引き継ぎます。短い質問などは分類がずれることがあります。一つの会話に複数分野の質問があれば、複数の索引に表示されます。
- 会話の分岐も読み込み、エクスポート内で現在の経路を判別できた場合はほかの経路に「別の分岐」を付けます。非表示メッセージと内部処理は対象外です。日時のない発言は除外して件数を表示します。本文中の Markdown は原文を読みやすいテキスト枠に表示します。
- 既存の制作日報や手書きメモには取り込み処理で書き込みません。生成ノートにメモを足すときは、自動生成の終了行 `<!-- chatgpt-import:end -->` の下に書けます。生成範囲内に手動編集が見つかると、そのノートを保護し、終了コード 2 と対象パスを表示します。手編集したノートを別名で保存して出力先を空け、同じコマンドを再実行すると、最新版と手編集版の両方が残ります。
- 期間を変えるには `--since 2026-09-15` のように指定します。以前取り込んだ日付は保管庫に残ります。保管庫とサブフォルダは、既存の日報と共通の `OBSIDIAN_VAULT`・`OBSIDIAN_FOLDER` または `--vault`・`--folder` で指定できます。
- 原本 ZIP、展開フォルダ、保管庫は公開リポジトリの外に置いてください。プログラムの処理は端末内で完結し、Git 管理下への書き出しを拒否します。2台で保管庫を同期する場合は、片方で取り込みを終えて同期が済んでからもう片方で開いてください。

## 仮想データで動作確認

個人の ZIP や保管庫は不要です。テストが一時フォルダに架空の会話・添付・日報を作ります。日報との連携テストには Node.js を使います。

```bash
python3 tests/test_obsidian_chatgpt.py -v
```

```powershell
py -3 -X utf8 tests\test_obsidian_chatgpt.py -v
```
