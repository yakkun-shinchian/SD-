#!/usr/bin/env node
// videos/videos.json から、Instagram 動画 1 本ごとの解説ページ・一覧ページ・sitemap.xml・robots.txt を生成します。
// Google / Yahoo! JAPAN（Google の検索エンジンを利用）に「動画」として正しく認識させるための構造化データ
// （VideoObject・BreadcrumbList）、canonical、OGP を各ページに入れます。
//
//   SITE_URL=https://yakkun-shinchian.github.io/SD- node tools/build-video-pages.mjs
//
// 任意の環境変数:
//   SITE_URL          公開 URL（末尾スラッシュなし）。既定は GitHub Pages の URL
//   GSC_VERIFICATION  Google Search Console の所有権確認コード（meta タグ方式）
//   IG_HANDLE         Instagram のアカウント名（@ なし、既定 yakubon_studio）。ページ内のフォロー導線に使います
//
// videos.json の各要素で手動上書きできる項目:
//   keyword  検索で上位を狙う言葉（例: "骨髄内輸液 看護 手順"）。タイトルと説明文の先頭に入ります
//   title    ページタイトル（未指定ならキャプション 1 行目から自動生成）
//   summary  説明文（未指定ならキャプションから自動生成）
//   points   ["要点1", "要点2", ...] 本文の「この動画でわかること」
//   hidden   true にするとページを作りません
import { readFile, writeFile, readdir, unlink } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const DIR = join(ROOT, "videos");
const SITE = (process.env.SITE_URL || "https://yakkun-shinchian.github.io/SD-").replace(/\/$/, "");
const GSC = process.env.GSC_VERIFICATION || "";
const HANDLE = (process.env.IG_HANDLE || "yakubon_studio").replace(/^@/, "");
const BRAND = "YAKUBON STUDIO";
const GENRE = "看護・医療解説";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
// JSON-LD を <script> に埋め込むときに </script> で閉じられないようにする
const ld = (o) => JSON.stringify(o, null, 2).replace(/</g, "\\u003c");

const HASHTAG = /[#＃][^\s#＃]+/g;
const EMOJI = /[\p{Extended_Pictographic}\u{FE0F}\u{200D}]/gu;
const clean = (s) => s.replace(HASHTAG, "").replace(EMOJI, "").replace(/[ \t　]+/g, " ").trim();
const cut = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

function derive(v) {
  const lines = (v.caption || "").split(/\r?\n/).map(clean).filter(Boolean);
  const tags = [...new Set(((v.caption || "").match(HASHTAG) || []).map((t) => t.slice(1)))];
  const head = v.title || lines[0] || `${GENRE}動画（${v.timestamp.slice(0, 10)}）`;
  // キーワードを先頭に置く（検索結果で太字になりやすく、クリック率に効きます）
  const title = v.keyword && !head.includes(v.keyword) ? `${v.keyword}｜${head}` : head;
  const body = lines.join(" ");
  const summary = v.summary || cut([v.keyword, body].filter(Boolean).join("。") || title, 120);
  return { ...v, title: cut(title, 40), summary, lines, tags, date: v.timestamp.slice(0, 10) };
}

const pageUrl = (v) => `${SITE}/videos/${v.shortcode}.html`;
const thumbUrl = (v) => (!v.thumbnail ? "" : /^https?:/.test(v.thumbnail) ? v.thumbnail : `${SITE}/videos/${v.thumbnail}`);

const head = ({ title, desc, url, image, type = "website", jsonld = [] }) => `<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)}</title>
<meta name="description" content="${esc(desc)}">
<link rel="canonical" href="${esc(url)}">
<meta name="robots" content="index, follow, max-image-preview:large, max-video-preview:-1">
${GSC ? `<meta name="google-site-verification" content="${esc(GSC)}">\n` : ""}<meta property="og:type" content="${type}">
<meta property="og:site_name" content="${BRAND}">
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(desc)}">
<meta property="og:url" content="${esc(url)}">
${image ? `<meta property="og:image" content="${esc(image)}">\n` : ""}<meta name="twitter:card" content="${image ? "summary_large_image" : "summary"}">
<link rel="stylesheet" href="videos.css">
${jsonld.map((o) => `<script type="application/ld+json">\n${ld(o)}\n</script>`).join("\n")}
</head>
<body>
`;

const follow = HANDLE
  ? `<p class="follow"><a href="https://www.instagram.com/${esc(HANDLE)}/" rel="me">Instagram @${esc(HANDLE)} をフォローする</a></p>`
  : "";

function videoPage(v, related) {
  const url = pageUrl(v);
  const thumb = thumbUrl(v);
  const video = {
    "@context": "https://schema.org",
    "@type": "VideoObject",
    name: v.title,
    description: v.summary,
    uploadDate: v.timestamp,
    ...(thumb ? { thumbnailUrl: [thumb] } : {}),
    embedUrl: `${v.permalink.replace(/\/?(\?.*)?$/, "/")}embed/`,
    url,
    inLanguage: "ja",
    keywords: [v.keyword, ...v.tags].filter(Boolean).join(", "),
    publisher: { "@type": "Organization", name: BRAND },
    potentialAction: { "@type": "WatchAction", target: v.permalink },
  };
  const crumbs = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: [
      { "@type": "ListItem", position: 1, name: `${GENRE}動画一覧`, item: `${SITE}/videos/` },
      { "@type": "ListItem", position: 2, name: v.title, item: url },
    ],
  };
  const points = v.points?.length ? v.points : v.lines.slice(1, 6);
  return `${head({ title: `${v.title}｜${BRAND}`, desc: v.summary, url, image: thumb, type: "video.other", jsonld: [video, crumbs] })}<header class="site"><a href="./">${BRAND}｜${GENRE}動画</a></header>
<main>
<nav class="crumbs"><a href="./">動画一覧</a> › <span>${esc(v.title)}</span></nav>
<article>
<h1>${esc(v.title)}</h1>
<p class="meta"><time datetime="${esc(v.timestamp)}">${esc(v.date)}</time> 公開</p>
<blockquote class="instagram-media" data-instgrm-permalink="${esc(v.permalink)}" data-instgrm-version="14">
<a href="${esc(v.permalink)}">Instagram で動画を見る</a>
</blockquote>
<p class="lead">${esc(v.summary)}</p>
${points.length ? `<h2>この動画でわかること</h2>\n<ul>${points.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}
${v.lines.length ? `<h2>動画の解説（キャプション全文）</h2>\n${v.lines.map((l) => `<p>${esc(l)}</p>`).join("\n")}` : ""}
${v.tags.length ? `<p class="tags">${v.tags.map((t) => `<span>#${esc(t)}</span>`).join(" ")}</p>` : ""}
<p class="watch"><a href="${esc(v.permalink)}">Instagram で動画を見る</a></p>
${follow}
</article>
${related.length ? `<aside><h2>ほかの動画</h2><ul>${related.map((r) => `<li><a href="${esc(r.shortcode)}.html">${esc(r.title)}</a></li>`).join("")}</ul></aside>` : ""}
<p class="disclaimer">本ページは看護・医療の学習を目的とした解説です。実際の診療・看護は、所属施設の手順と医師の指示に従ってください。</p>
</main>
<script async src="https://www.instagram.com/embed.js"></script>
</body>
</html>
`;
}

function indexPage(list) {
  const url = `${SITE}/videos/`;
  const itemList = {
    "@context": "https://schema.org",
    "@type": "ItemList",
    itemListElement: list.map((v, i) => ({ "@type": "ListItem", position: i + 1, url: pageUrl(v) })),
  };
  return `${head({ title: `${GENRE}動画一覧｜${BRAND}`, desc: `看護学生・新人看護師向けの${GENRE}ショート動画の一覧です。解剖生理、疾患、看護技術、国家試験対策をわかりやすく解説しています。`, url, image: list[0] && thumbUrl(list[0]), jsonld: [itemList] })}<header class="site"><a href="./">${BRAND}｜${GENRE}動画</a></header>
<main>
<h1>${GENRE}動画一覧</h1>
<p class="lead">看護学生・新人看護師向けのショート動画を、解説つきでまとめています。</p>
${follow}
<ul class="grid">
${list.map((v) => `<li><a href="${esc(v.shortcode)}.html">${v.thumbnail ? `<img src="${esc(v.thumbnail)}" alt="${esc(v.title)}" loading="lazy" width="320" height="568">` : ""}<strong>${esc(v.title)}</strong><time datetime="${esc(v.timestamp)}">${esc(v.date)}</time></a></li>`).join("\n")}
</ul>
</main>
</body>
</html>
`;
}

// ---- 生成 ----
const raw = JSON.parse(await readFile(join(DIR, "videos.json"), "utf8"));
const list = raw.filter((v) => !v.hidden && v.permalink && v.timestamp).map(derive)
  .sort((a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp));

// 前回生成して今回なくなったページを削除（手書きの index/videos.css 以外の *.html）
const keep = new Set(list.map((v) => `${v.shortcode}.html`).concat("index.html"));
for (const f of await readdir(DIR)) {
  if (f.endsWith(".html") && !keep.has(f)) await unlink(join(DIR, f));
}

for (const [i, v] of list.entries()) {
  const related = list.filter((_, j) => j !== i).slice(0, 6);
  await writeFile(join(DIR, `${v.shortcode}.html`), videoPage(v, related));
}
await writeFile(join(DIR, "index.html"), indexPage(list));

// sitemap.xml（サイト全体）と robots.txt
const today = new Date().toISOString().slice(0, 10);
const staticPages = ["", "nurse.html", "radiology.html", "labs.html", "dx.html"];
const urls = [
  ...staticPages.map((p) => ({ loc: `${SITE}/${p}`, lastmod: today })),
  { loc: `${SITE}/videos/`, lastmod: list[0]?.date || today },
  ...list.map((v) => ({ loc: pageUrl(v), lastmod: v.date, thumb: thumbUrl(v), v })),
];
const sitemap = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:video="http://www.google.com/schemas/sitemap-video/1.1">
${urls.map((u) => `  <url>
    <loc>${esc(u.loc)}</loc>
    <lastmod>${u.lastmod}</lastmod>${u.v && u.thumb ? `
    <video:video>
      <video:thumbnail_loc>${esc(u.thumb)}</video:thumbnail_loc>
      <video:title>${esc(u.v.title)}</video:title>
      <video:description>${esc(u.v.summary)}</video:description>
      <video:player_loc>${esc(u.v.permalink.replace(/\/?(\?.*)?$/, "/"))}embed/</video:player_loc>
      <video:publication_date>${esc(u.v.timestamp)}</video:publication_date>
    </video:video>` : ""}
  </url>`).join("\n")}
</urlset>
`;
await writeFile(join(ROOT, "sitemap.xml"), sitemap);
await writeFile(join(ROOT, "robots.txt"), `User-agent: *\nAllow: /\n\nSitemap: ${SITE}/sitemap.xml\n`);

console.log(`動画ページ ${list.length} 本・一覧ページ・sitemap.xml・robots.txt を生成しました（${SITE}）。`);
