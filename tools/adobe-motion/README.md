# YAKUBON 医療動画 Adobeモーション

胎児循環 C10 の動脈管クローズアップを使う、無音の動作確認用テンプレート。9:16、1080×1920、24fps、各5秒。元画像と背景は配布用の C10_inputs.zip に同梱。リポジトリには含めない。

## After Effects で開く

1. YakubonMotion.jsx を Raw からダウンロードし、C10_inputs.zip を展開する。既存の作業を保存してから、新規プロジェクトで作業する。
2. ファイル → スクリプト → スクリプトファイルを実行 → YakubonMotion.jsx を選択する。
3. 01_original.png（血球あり）、02_clean.png（血球なし）の順に選択する。
4. C10 L1 L2 L3 で比較する。0–5秒は原画に寄って戻る。5–10秒はカメラを固定して経路上に血球を流す。10–15秒は前後差と視差を付けて寄る。奥行きは平面への投影。心臓や血管自体の変形は含まない。
5. RBC コンポを編集すると各血球に反映される。個別の C10 L2 などを選び、レンダーキューへ追加し H.264 で書き出す。必要なら Premiere で音声を合わせる。スクリプトは外部通信、プロジェクト保存、書き出しを自動実行しない。Node や Blender は AE 版には不要。

## AE を使わない動作確認

Node.js 22.12以上、FFmpeg（libx264）を用意し、このフォルダ内で実行する。Windows でも各コマンドを個別に実行可能。ファイルはローカルに置く。

```sh
npm install --no-save --package-lock=false @napi-rs/canvas@0.1.100 sharp@0.35.6
node check.cjs
node preview.cjs C10_inputs/01_original.png C10_inputs/02_clean.png compare.mp4 123
node preview.cjs C10_inputs/01_original.png C10_inputs/02_clean.png flow.mp4 2
```

末尾は 1、2、3、123 のいずれかを指定。新しい出力名を使う。共通の frame() で毎フレームの位置、向き、サイズ、不透明度を計算する。プレビューのシェーディングはグラデーション、AE は編集用のシェイプ。AE での描画結果は別途確認する。check.cjs は C10 の経路数、進行方向、数値、ループ境界、固定カメラを検査する。AE 本体や医学的妥当性のテストは含まない。

## 別の原画への応用

コピーした JSX の routes を差し替える。左上が原点、横540・縦960に換算した点列 p を進行順に並べる。count は個数、turns は5秒あたりの通過回数（正の整数）、width は左右のずれ幅。経路や個数を変えたら check.cjs の期待値も更新する。血管壁からはみ出さないよう合流部、手前の構造との重なり、流入出を目視確認する。ほかの部位や出生後の循環にこの経路を転用しない。

血流方向は[フィラデルフィア小児病院の胎児循環解説](https://www.chop.edu/conditions-diseases/fetal-circulation)を参照。画像編集した背景は原画と細部が異なる。血球のサイズ、数、流速、脈動、色は模式表現で、臨床的な測定やシミュレーションには使えない。
