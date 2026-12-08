# C2 縦型30秒テンプレート

完成したC2のPNGを1枚用意すると、冒頭の全体図から読み上げ箇所へゆっくり寄り、最後の重要語を蛍光ライムで囲んで全体図に戻ります。WindowsとMacのどちらも Python、Pillow、NumPy、FFmpeg で書き出せます。台本から音声も作る場合は、無料のVOICEVOXを起動してください。

| ファイル | 役割 |
| --- | --- |
| [timeline.json](timeline.json) | 案件ごとにコピーして編集する設定。原図、座標、台本、時刻、色を指定 |
| [c2.py](c2.py) | 既存の [render.py](../../motion/render.py) を呼び出し、MP4を書き出す共通の起動スクリプト |

## 初回の準備

次のコマンドはWindowsのPowerShellとMacのターミナルで共通です。Gitが入った端末で実行すると、このテンプレートとレンダラーを含む作業用コピーができます。すでにこの版のリポジトリをお持ちなら、そのルートから始めてください。mainへの取り込み後は、cloneのブランチ名に main も指定できます。

```sh
git clone --depth 1 --filter=blob:none --sparse --branch codex/c2-30s-portable https://github.com/yakkun-shinchian/SD-.git YAKUBON-C2
cd YAKUBON-C2
git sparse-checkout set studio/templates/c2_30s studio/motion
```

**Windows 11 · PowerShell**

Python 3.12とFFmpegが必要です。未導入なら次を実行し、PowerShellを開き直してリポジトリに戻ってください。

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Gyan.FFmpeg
```

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install Pillow numpy
ffmpeg -version
New-Item -ItemType Directory -Path jobs\map01
Copy-Item studio\templates\c2_30s\timeline.json jobs\map01\timeline.json
```

**Mac · ターミナル**

Homebrewを利用する場合は次のとおりです。Python 3とFFmpegを導入済みなら1行目を省けます。

```sh
brew install python ffmpeg
python3 -m venv .venv
.venv/bin/python -m pip install Pillow numpy
ffmpeg -version
mkdir -p jobs/map01
cp studio/templates/c2_30s/timeline.json jobs/map01/timeline.json
```

## 最初の1本を書き出す

1. 案件の原図をコピーして `jobs/map01/source.png` に置きます。手元のPNGを直接参照する場合は、案件の `timeline.json` の `image` にそのパスを書けます。
2. 初期設定の台本・座標は、YAKUBON STUDIOの「薬別マップ①」原図（`YAKUBON_C2_PD1_Map_01.png`、1350 × 2400）に対応しています。ほかの原図では次節の座標と読みを先に変更してください。原図の入手元はご自身の保存済み素材です。
3. VOICEVOXで「四国めたん／ノーマル」を利用できる状態にし、アプリを起動したまま、次のコマンドを実行します。

| 用途 | Windows（PowerShell） | Mac（ターミナル） |
| --- | --- | --- |
| 四国めたん、話速1.30で合成して出力 | `.\.venv\Scripts\python.exe studio/templates/c2_30s/c2.py jobs/map01/timeline.json --voicevox` | `.venv/bin/python studio/templates/c2_30s/c2.py jobs/map01/timeline.json --voicevox` |
| 手元の収録済みWAVで出力 | `.\.venv\Scripts\python.exe studio/templates/c2_30s/c2.py jobs/map01/timeline.json` | `.venv/bin/python studio/templates/c2_30s/c2.py jobs/map01/timeline.json` |
| 短音だけで動き・タイミングを確認 | `.\.venv\Scripts\python.exe studio/templates/c2_30s/c2.py jobs/map01/timeline.json --test-tone` | `.venv/bin/python studio/templates/c2_30s/c2.py jobs/map01/timeline.json --test-tone` |

完成ファイルは `jobs/map01/C2_30s.mp4`、短音版は `jobs/map01/C2_timing_test.mp4` です。再書き出しは末尾に `-o jobs/map01/C2_take02.mp4` のように新しい名前を指定してください。原図は読み取り専用で扱い、既存の出力と同名なら処理を止めます。

## 原図・台本・強調を差し替える

`timeline.json` はUTF-8のJSONです。相対パスの基準はこのファイルのある場所です。WindowsでもJSON内のパスには `/` を使えます。

| 項目 | 編集方法 |
| --- | --- |
| 原図 | `image` にPNGを指定。初期の論理座標系は1080 × 1920。9:16の高解像度画像も同じ座標系を使えます。比率が異なる場合は `source_size` を実寸に合わせ、座標も実寸で設定 |
| 強調位置 | `anchors` の各値は左上原点の `[左, 上, 幅, 高さ]`。語句の文字枠を指定。1350 × 2400の画像上で測った値を初期設定に書く場合は4値をそれぞれ0.8倍 |
| ナレーション | `narration.segments[].speak` にひらがなの読み、`at` に動画先頭からの開始秒。対応する重要語を文頭に置くと発音と線を合わせやすくなります |
| カメラ | `camera[].focus` はアンカー名または `"full"`。初期設定は最大1.22倍、各発話の0.55秒前から移動。全体表示は0〜2.35秒と28.20〜30.00秒 |
| 強調色 | `overlays[].color` は16進色。緑 `#45DF95`、青 `#55ADFF`、黄 `#FFE05A`、オレンジ `#FF9B47`、ピンク `#FF81B8` は下線。最後の重要語は蛍光ライム `#CCFF00` の角丸枠 |
| 語句との同期 | `start: "n2.start"` はクリップ開始、`until: "n2.end"` はクリップ終了からフェード開始。`dur` は線を描く時間。文中の語を強調する場合は、確定WAVを聴いて測った値に変更。例として、0.42〜1.16秒の語なら `"start": "n2.start+0.42", "until": "n2.start+1.16"` |
| 最後の全体図 | 蛍光ライムは23.50秒から。初期設定では声の終了後0.4秒で枠が消え、27.50〜28.20秒に全体図へ戻ります。末尾まで原図を読めるよう、画面フェードは0に設定 |

原図の文字や図は一枚絵のまま一緒に移動します。色付きの下線と枠は別レイヤーで描画します。黒背景にも強調色が見える方式です。

### 四国めたんの音声

- **自動合成**　`--voicevox` は端末内の `127.0.0.1:50021` から「四国めたん／ノーマル」のスタイルIDを取得します。各台詞で `/audio_query` に続いて `speedScale=1.3` を指定して `/synthesis` を呼び、返ったWAVの実尺をそのまま使います。合成WAVは一時ファイルです。
- **発音を調整したいとき**　VOICEVOXの画面で四国めたん・話速1.30に設定し、各台詞を16-bit PCM WAVで個別に保存します。`voice/intro.wav`、`voice/n1.wav`〜`voice/n6.wav` を案件フォルダへ置き、表の「手元の収録済みWAVで出力」を実行します。外部WAVでは再加速を行いません。話者と収録速度は書き出し元で確認してください。
- **声が長いとき**　エラーに出た音声IDの台詞を短くするか `at` を調整します。次の声や30秒の末尾に重なる音声、最後の全体図への移動にかかるマーカーは書き出し前に検出します。語句単位の同期は試聴で調整してください。
- **公開時**　概要欄などに `VOICEVOX:四国めたん` とクレジットを記載してください。[公式ガイド](https://voicevox.hiroshiba.jp/qa/)・[音声ライブラリ利用規約](https://github.com/VOICEVOX/voicevox_resource/blob/main/engine/README.md)

## 互換性と検証結果

設定は既存の汎用タイムラインを使います。M3/M4の `profile` は指定しません。既存の `Timeline`、`Camera`、`prepare_overlays`、`render_frame`、`build_narration`、`build_audio` が座標、描画、ミックスを処理します。C2の起動スクリプトがフレームを順次FFmpegへ渡すため、WindowsでもPOSIXの `fork` に依存しません。[既存のタイムライン仕様](../../README.md)

「薬別マップ①」の実際の原図と試験音で、以下をLinux環境で検証しました。

| 確認項目 | 結果 |
| --- | --- |
| タイムライン | 手元WAV方式の同一JSONが既存 `render.py --validate-only` を通過。既存CLIでも冒頭・ライム枠・末尾の3枚を描画 |
| 映像 | 1080 × 1920、30 fps、900フレーム、映像・音声とも30.000秒。H.264 High@4.1、avc1、yuv420p、AAC-LC、48 kHz・ステレオ。faststartの `moov` が映像データより前にあることを確認 |
| 全体図と色 | エンコード前の最初と最後のフレームは、原図を出力サイズに縮小したものと全画素一致。MP4をデコードして全6色の位置と冒頭・末尾を照合 |
| 音声と保存 | 7クリップの短音を予定時刻で検出。出力前後で原図のSHA-256が一致。既存MP4の上書き拒否・尺超過の検出を確認 |
| 実機・実声 | VOICEVOXへの話速指定とWAVの実尺保持は模擬APIで確認。実際の四国めたんの発音と語句同期、Windows・Macでの実行、iPad実機での再生は未検証 |

iPadの「ファイル」に完成MP4を保存し、冒頭の全体図、最後の枠、全体図に戻ったあとの文字と音声を確認できます。[Appleの対応形式](https://support.apple.com/ja-jp/111978)・[VOICEVOXの導入](https://voicevox.hiroshiba.jp/)・[FFmpegの入手先](https://ffmpeg.org/download.html)
