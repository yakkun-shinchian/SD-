# Claude の履歴を Obsidian に入れ、ChatGPT・自分のメモとつなぐ

`tools/obsidian-claude.py` は次の二つを行います。

1. **Claude の会話を日付ごとのノートにする**：claude.ai のチャットと、PC の Claude Code の会話が対象です。
2. **保管庫全体を「キーワード」でつなぐ**：Claude・ChatGPT・日報・自分で書いたメモを同じ語でつなぎます。グラフビューでは、キーワードを中心に全部が一つの銀河のように見えます。

自分のメモ・日報・ChatGPT のノートには**一切書き込みません**（読むだけです）。つながりは、新しく作る「キーワード」ノートの側からリンクを張って作ります。

## 用意するもの

| 取り込み元 | 取り方 |
|---|---|
| claude.ai のチャット（契約開始からの全部） | claude.ai →「設定」→「プライバシー」→「データをエクスポート」。メールで届く ZIP をダウンロードします（リンクの有効期限は短いので早めに） |
| Claude Code の会話 | PC の `~/.claude/projects/`（Windows は `C:\Users\<名前>\.claude\projects`）。自動で読みます |
| ChatGPT | 先に `tools/obsidian-chatgpt.py`（PR #45）で取り込んでおくと、同じ日・同じ分野・同じキーワードで自動的につながります |

⚠ Claude Code の会話記録は、既定では **30日** で PC から消えます。このツールは一度取り込んだ発言を保管庫の `Claude/.import.json` に残すので、こまめに（週1回など）実行すると消える前に保存できます。過去の分は claude.ai のエクスポートで補えます。

## 実行（Windows PowerShell）

```powershell
$env:OBSIDIAN_VAULT = "$env:USERPROFILE\Documents\ObsidianVault"   # 自分の保管庫に合わせる
py -3 -X utf8 tools\obsidian-claude.py --export "$env:USERPROFILE\Downloads\claude-export.zip" --dry-run
py -3 -X utf8 tools\obsidian-claude.py --export "$env:USERPROFILE\Downloads\claude-export.zip"
```

## 実行（Mac）

```bash
export OBSIDIAN_VAULT="$HOME/Documents/ObsidianVault"
python3 tools/obsidian-claude.py --export ~/Downloads/claude-export.zip --dry-run
python3 tools/obsidian-claude.py --export ~/Downloads/claude-export.zip
```

`--dry-run` は書き込まずに件数だけを表示します。2回目以降は `--export` を省けます。その場合は Claude Code の新しい分だけを足し、つながりを作り直します。

おすすめの順番は次のとおりです。

1. ChatGPT の取り込み（`obsidian-chatgpt.py`）
2. 日報（`obsidian-daily.mjs`）
3. 最後にこのツール

最後に動かすと、ほかの二つで作ったノートもまとめてつながります。

## Obsidian で開く場所

まず **NurseTube → つながり → ハブ** を開きます。

| 場所 | 内容 |
|---|---|
| つながり/ハブ.md | 全体の入口。Claude・ChatGPT の索引、分野、よく出るキーワードの順 |
| つながり/キーワード/〇〇.md | その語を含むノートを「個人メモ／Claude／ChatGPT／日報」に分けて一覧 |
| つながり/キーワード一覧.md | **自分で語を足す場所**。`- 若返り` のように 1 行 1 語で書くと、次の実行で加わります。このファイルは上書きしません |
| Claude/日付別/Claude-YYYY-MM-DD.md | その日の質問と回答。同じ日の日報・ChatGPT へのリンク付き |
| Claude/分野別/ | 看護学習・医療教材制作・AI・プログラミング・その他の相談（ChatGPT と同じ4分野） |

グラフビューで「銀河」をきれいに見るには、フィルターで `path:NurseTube/Claude/日付別` などを色分けすると、出どころごとに星の色が変わります。

## 安全のための決まり

- 保管庫が Git 管理下（このリポジトリなど）にあると、取り込みを拒否します。会話が公開リポジトリに入らないようにするためです。
- 生成したノートは `<!-- claude-import:begin -->`〜`<!-- claude-import:end -->` で囲んであります。**end 行の下に書いたメモは残ります。**
- 同じ名前の手書きノートがあれば、そのノートには触れず、終了コード 2 と場所を表示します。
- 回答は既定で 4000 字までです（`--max-answer 0` で全文）。質問は全文を残します。
- `--since 2026-06-01` のように指定すると、その日より前は取り込みません。

## 仮想データでの動作確認

```bash
python3 tests/test_obsidian_claude.py -v
```
