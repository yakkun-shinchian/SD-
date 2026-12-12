#!/usr/bin/env node
// Instagram の自分の投稿から「直近 N 日の動画（リール）」を取得し、videos/videos.json に統合します。
// 必要: 環境変数 IG_ACCESS_TOKEN（Instagram API with Instagram Login の長期アクセストークン）
// 任意: IG_DAYS（既定 45）
//
//   IG_ACCESS_TOKEN=xxxx node tools/fetch-instagram.mjs
//
// 既存の videos.json にある手動項目（keyword / title / summary / points / hidden）は上書きしません。
import { readFile, writeFile, mkdir } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const OUT = join(ROOT, "videos", "videos.json");
const TOKEN = process.env.IG_ACCESS_TOKEN;
const DAYS = Number(process.env.IG_DAYS || 45);
const API = "https://graph.instagram.com/v21.0";
const FIELDS = "id,caption,media_type,media_product_type,permalink,thumbnail_url,timestamp";

if (!TOKEN) {
  console.error("IG_ACCESS_TOKEN が設定されていません。README の「Instagram 動画の検索対策」を参照してください。");
  process.exit(1);
}

const since = Date.now() - DAYS * 86400e3;

async function fetchAll() {
  const items = [];
  let url = `${API}/me/media?fields=${FIELDS}&limit=50&access_token=${encodeURIComponent(TOKEN)}`;
  while (url) {
    const res = await fetch(url);
    const body = await res.json();
    if (!res.ok) throw new Error(`Instagram API エラー: ${JSON.stringify(body.error || body)}`);
    let reachedOld = false;
    for (const m of body.data || []) {
      if (Date.parse(m.timestamp) < since) { reachedOld = true; continue; }
      if (m.media_type === "VIDEO" || m.media_product_type === "REELS") items.push(m);
    }
    url = reachedOld ? null : body.paging?.next || null; // 新しい順なので、期間外に入ったら打ち切り
  }
  return items;
}

const shortcode = (permalink) => (permalink.match(/\/(?:reel|p|tv)\/([^/?#]+)/) || [])[1];

let existing = [];
try { existing = JSON.parse(await readFile(OUT, "utf8")); } catch { /* 初回 */ }
const byId = new Map(existing.map((v) => [v.id, v]));

const fetched = await fetchAll();
for (const m of fetched) {
  const prev = byId.get(m.id) || {};
  byId.set(m.id, {
    ...prev, // 手動で足した keyword / title / summary などを残す
    id: m.id,
    shortcode: shortcode(m.permalink) || m.id,
    permalink: m.permalink,
    caption: m.caption || "",
    thumbnail: m.thumbnail_url || prev.thumbnail || "",
    timestamp: m.timestamp,
  });
}

// Instagram の画像 URL は期限付きなので、サムネイルはリポジトリに保存します（検索結果の動画サムネイル用）。
const THUMBS = join(ROOT, "videos", "thumbs");
await mkdir(THUMBS, { recursive: true });
for (const m of fetched) {
  const v = byId.get(m.id);
  if (!m.thumbnail_url) continue;
  try {
    const res = await fetch(m.thumbnail_url);
    if (!res.ok) throw new Error(String(res.status));
    await writeFile(join(THUMBS, `${v.shortcode}.jpg`), Buffer.from(await res.arrayBuffer()));
    v.thumbnail = `thumbs/${v.shortcode}.jpg`;
  } catch (e) {
    console.warn(`サムネイル取得に失敗しました（${v.shortcode}）: ${e.message}`);
  }
}

const all = [...byId.values()].sort((a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp));
await mkdir(dirname(OUT), { recursive: true });
await writeFile(OUT, JSON.stringify(all, null, 2) + "\n");
console.log(`直近 ${DAYS} 日の動画 ${fetched.length} 本を取得しました（videos.json 合計 ${all.length} 本）。`);
