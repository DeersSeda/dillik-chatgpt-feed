// shopby 네이버 EP(노출=노출, 연동대상=Y 상품만 포함) -> ChatGPT Business Hub 상품 피드(CSV)
// GitHub Actions가 주기적으로 실행해서 public/feed.csv 를 만들고 GitHub Pages로 배포합니다.
import { mkdirSync, writeFileSync } from "node:fs";

const EP_URL =
  "https://api-storage.cloud.toast.com/v1/AUTH_69db659103894b00aa9f8b28aa62fe8e/ep-shopby/81647/all_ep.txt";
const SELLER_NAME = "딜릭";
const SELLER_URL = "https://dillik.com";
const COUNTRY = "KR";
const CURRENCY = "KRW";

const COLUMNS = [
  "item_id", "title", "description", "url", "brand", "seller_name", "seller_url",
  "image_url", "additional_image_urls", "availability", "price", "sale_price",
  "condition", "product_category", "shipping_price", "review_count", "star_rating",
  "target_countries", "store_country", "is_eligible_search",
];

const https = (u) => (u || "").trim().replace(/^http:\/\//i, "https://");
const money = (n) => `${Math.round(Number(n))} ${CURRENCY}`;
const csvCell = (v) => {
  const s = v == null ? "" : String(v);
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

function convertEp(epText) {
  const lines = epText.replace(/^\uFEFF/, "").split(/\r?\n/).filter(Boolean);
  const head = lines[0].split("\t");
  const out = [COLUMNS.join(",")];
  let count = 0;

  for (const line of lines.slice(1)) {
    const v = line.split("\t");
    const r = {};
    head.forEach((h, i) => (r[h] = (v[i] ?? "").trim()));

    const productNo = (r.link.match(/products\/(\d+)/) || [])[1];
    if (!productNo || !r.title || !r.image_link || r.adult === "Y") continue;

    const normal = Number(r.normal_price) || 0;
    const current = Number(r.price_pc) || normal;
    const regular = Math.max(normal, current);
    if (regular <= 0) continue;

    const cats = [r.category_name1, r.category_name2, r.category_name3, r.category_name4].filter(Boolean);
    const brand = r.brand || r.maker || SELLER_NAME;
    const tags = (r.search_tag || "").split("|").map((t) => t.trim()).filter(Boolean);

    const descParts = [r.title];
    if (r.brand) descParts.push(`브랜드: ${r.brand}`);
    if (cats.length) descParts.push(`카테고리: ${cats.join(" > ")}`);
    if (r.origin) descParts.push(`원산지: ${r.origin}`);
    if (tags.length) descParts.push(`키워드: ${tags.join(", ")}`);
    const description = descParts.join(" / ").slice(0, 5000);

    const addImgs = (r.add_image_link || "")
      .split("|").map(https).filter(Boolean).map((u) => u.replace(/,/g, "%2C")).join(",");

    const condition = /중고/.test(r.condition) ? "used" : /리퍼/.test(r.condition) ? "refurbished" : "new";
    const reviews = Number(r.review_count) || 0;
    const rating = Number(r.satisfylevel) || 0;
    const ship = r.shipping === "" ? "" : Number(r.shipping);

    const row = {
      item_id: productNo,
      title: r.title.slice(0, 150),
      description,
      url: `https://dillik.com/products/${productNo}`,
      brand,
      seller_name: SELLER_NAME,
      seller_url: SELLER_URL,
      image_url: https(r.image_link),
      additional_image_urls: addImgs,
      availability: "in_stock", // EP에는 판매중 상품만 포함됨
      price: money(regular),
      sale_price: current < regular ? money(current) : "",
      condition,
      product_category: cats.join(" > "),
      shipping_price: ship === "" || isNaN(ship) ? "" : money(ship),
      review_count: reviews > 0 ? reviews : "",
      star_rating: reviews > 0 && rating > 0 ? rating.toFixed(2) : "",
      target_countries: JSON.stringify([COUNTRY]),
      store_country: COUNTRY,
      is_eligible_search: "true",
    };
    out.push(COLUMNS.map((c) => csvCell(row[c])).join(","));
    count++;
  }
  return { csv: "\uFEFF" + out.join("\r\n") + "\r\n", count };
}


const res = await fetch(EP_URL, { headers: { "cache-control": "no-cache" } });
if (!res.ok) throw new Error("EP fetch failed: " + res.status);
const { csv, count } = convertEp(await res.text());
if (count < 100) throw new Error("Too few items (" + count + "), refusing to publish");

mkdirSync("public", { recursive: true });
writeFileSync("public/feed.csv", csv);
writeFileSync("public/status.json", JSON.stringify({
  items: count,
  ep_last_modified: res.headers.get("last-modified"),
  built_at: new Date().toISOString(),
}, null, 2) + "\n");
writeFileSync("public/.nojekyll", "");
console.log("feed.csv items:", count);
