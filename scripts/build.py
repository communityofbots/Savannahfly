#!/usr/bin/env python3
"""Generate the Savannah Fly Fishing Charters static site."""

from __future__ import annotations

import html
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source" / "savannahfly-source"
MD_DIR = SOURCE / "markdown"
MAP_PATH = ROOT / "assets" / "img" / "image-map.json"
POSTS_PER_PAGE = 12

PHONE_DISPLAY = "912-308-3700"
PHONE_TEL = "+19123083700"
EMAIL = "Savannahfly@msn.com"

NAV = [
    ("/", "Home"),
    ("/trips/", "Trips & Rates"),
    ("/fishing-savannah/", "Fishing Savannah"),
    ("/about/", "About"),
    ("/gallery/", "Gallery"),
    ("/videos/", "Videos"),
    ("/blog/", "Blog"),
    ("/contact/", "Contact"),
]

SKIP_MD = {
    "index.md",
    "rates-2.md",
    "contact.md",
    "capt-scott-wagner-bio.md",
    "surfing-georgia-coast-not-tybee.md",
    "fly-fishing-savannah-ga.md",
    "page__2.md",
    "page__293.md",
    "author__scott.md",
    "category__uncategorized.md",
    "tag__hilton-head-fly-fishing.md",
    "_shared-sidebar.md",
}

IMG_MD_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")

LINK_MD_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
YT_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:youtube\.com/(?:embed/|watch\?v=)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
IMG_URL_RE = re.compile(
    r"https?://(?:www\.)?savannahfly\.com(?:%20|\s)?/wp-content/uploads/[^)\s\"'<>]+",
    re.I,
)
SIZE_SUFFIX_RE = re.compile(
    r"-\d+x\d+(?=\.(?:jpe?g|png|gif|webp|bmp|jpeg)$)", re.I
)
VIDEO_RE = re.compile(
    r"https?://(?:www\.)?savannahfly\.com/wp-content/uploads/[^)\s\"'<>]+\.(?:mov|mp4|m4v)",
    re.I,
)

MOJIBAKE = {
    "â€™": "’",
    "â€˜": "‘",
    "â€œ": "“",
    "â€": "”",
    "â€“": "–",
    "â€”": "—",
    "â€¦": "…",
    "Â ": " ",
    "Â": "",
    "Ã©": "é",
    "Ã¨": "è",
}


def fix_text(value: str) -> str:
    if not value:
        return ""
    text = value.replace("\\_", "_")
    for bad, good in MOJIBAKE.items():
        text = text.replace(bad, good)
    text = text.replace("http://https://", "https://")
    return text


def original_url(url: str) -> str:
    url = url.strip().strip("<>")
    url = re.split(r'\s+"', url, maxsplit=1)[0].strip()
    url = unquote(url.strip().rstrip(".,;\"'"))
    url = url.replace("\\_", "_").replace("%20", "").replace(" ", "")
    url = SIZE_SUFFIX_RE.sub("", url)
    return url


def parse_front(md: str) -> dict:
    data = {
        "title": "",
        "source": "",
        "type": "",
        "published": "",
        "modified": "",
        "excerpt": "",
    }
    lines = md.splitlines()
    if lines and lines[0].startswith("# "):
        data["title"] = lines[0][2:].strip()
    for line in lines[:20]:
        if line.startswith("- Source:"):
            data["source"] = line.split(":", 1)[1].strip()
        elif line.startswith("- Type:"):
            data["type"] = line.split(":", 1)[1].strip()
        elif line.startswith("- Published:"):
            data["published"] = line.split(":", 1)[1].strip()
        elif line.startswith("- Modified:"):
            data["modified"] = line.split(":", 1)[1].strip()
        elif line.startswith("- Meta description:"):
            data["excerpt"] = line.split(":", 1)[1].strip()
    return data


def extract_section(md: str, start: str, ends: list[str]) -> str:
    if start not in md:
        return ""
    body = md.split(start, 1)[1]
    cut = len(body)
    for end in ends:
        idx = body.find(end)
        if idx != -1:
            cut = min(cut, idx)
    return body[:cut].strip()


def slug_from_source(source: str, fallback: str) -> str:
    if source.startswith("http"):
        path = urlparse(source).path.strip("/")
        if path:
            return path
    return fallback


def load_map() -> dict:
    if MAP_PATH.exists():
        return json.loads(MAP_PATH.read_text())
    return {"gallery": [], "blog": {}, "failed": []}


def gallery_lookup(image_map: dict) -> dict[str, dict]:
    lookup = {}
    for item in image_map.get("gallery", []):
        lookup[item["id"]] = item
        lookup[item["file"]] = item
    return lookup


def picture_html(item: dict, alt: str, sizes: str, eager: bool = False, css: str = "") -> str:
    variants = item["variants"]
    keys = sorted(variants, key=lambda k: int(k))
    largest = variants[keys[-1]]
    fallback = variants[keys[1]] if len(keys) > 1 and not eager else largest
    srcset = ", ".join(f"{variants[k]['src']} {variants[k]['width']}w" for k in keys)
    loading = "eager" if eager else "lazy"
    fetch = ' fetchpriority="high"' if eager else ""
    class_attr = f' class="{css}"' if css else ""
    return (
        f'<img{class_attr} src="{fallback["src"]}" srcset="{srcset}" sizes="{sizes}" '
        f'width="{largest["width"]}" height="{largest["height"]}" alt="{html.escape(alt)}" '
        f'loading="{loading}" decoding="async"{fetch}>'
    )


def blog_image_html(url: str, alt: str, image_map: dict) -> str:
    key = original_url(url)
    item = image_map.get("blog", {}).get(key)
    if not item:
        # Try matching by filename against gallery originals.
        name = Path(urlparse(key).path).name.lower()
        for g in image_map.get("gallery", []):
            original = g["file"].split("_", 2)[-1].lower()
            if original == name or original.replace("-scaled", "") == name.replace("-scaled", ""):
                return picture_html(g, alt or "Photo from a Savannah Fly trip", "(max-width: 800px) 100vw, 760px")
        return ""
    variants = item["variants"]
    keys = sorted(variants, key=lambda k: int(k))
    largest = variants[keys[-1]]
    srcset = ", ".join(f"{variants[k]['src']} {variants[k]['width']}w" for k in keys)
    clean_alt = alt.strip()
    if not clean_alt or clean_alt.lower().startswith("man in outdoor gear"):
        clean_alt = "Photo from a Savannah Fly Fishing Charters trip"
    return (
        f'<img src="{largest["src"]}" srcset="{srcset}" sizes="(max-width: 800px) 100vw, 760px" '
        f'width="{largest["width"]}" height="{largest["height"]}" alt="{html.escape(clean_alt)}" '
        f'loading="lazy" decoding="async">'
    )


def youtube_embed(video_id: str, title: str) -> str:
    return (
        f'<div class="video-frame"><iframe src="https://www.youtube.com/embed/{html.escape(video_id)}" '
        f'title="{html.escape(title)}" loading="lazy" allow="accelerometer; autoplay; clipboard-write; '
        f'encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen></iframe></div>'
    )


def rewrite_href(href: str) -> str:
    href = href.strip()
    if href.startswith("https://savannahfly.com/") or href.startswith("http://savannahfly.com/"):
        path = urlparse(href).path or "/"
        if path.startswith("/wp-content/"):
            return href
        href = path if path.endswith("/") or "." in Path(path).name else path + "/"
    if href.startswith("/tag/") or href.startswith("/category/") or href.startswith("/author/"):
        return "/blog/"
    # Old WordPress attachment permalinks: /YYYY/MM/post-slug/attachment-slug/
    parts = [p for p in href.split("/") if p]
    if len(parts) >= 4 and parts[0].isdigit() and parts[1].isdigit():
        return f"/{parts[2]}/"
    return href


def content_to_html(raw: str, image_map: dict, title: str) -> tuple[str, list[str], list[str]]:
    text = fix_text(raw)
    images: list[str] = []
    videos: list[str] = []
    tokens: dict[str, str] = {}
    counter = 0

    def stash(fragment: str) -> str:
        nonlocal counter
        key = f"@@TOKEN{counter}@@"
        tokens[key] = fragment
        counter += 1
        return key

    def image_fragment(alt: str, url: str) -> str:
        url = url.strip().strip("<>")
        url = re.split(r'\s+"', url, maxsplit=1)[0].strip()
        if "wp-content/uploads" in url and re.search(r"\.(jpe?g|png|gif|webp|bmp|jpeg)", url, re.I):
            tag = blog_image_html(url, alt, image_map)
            if tag:
                images.append(original_url(url))
                return stash(tag)
        return ""

    # Drop tag-cloud lines that WordPress appended to some reports.
    cleaned_lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if re.fullmatch(r"\[[^\]]+\]\(https?://savannahfly\.com/tag/[^)]+\)", stripped):
            continue
        cleaned_lines.append(line)
    text = "\n".join(cleaned_lines)

    def replace_linked_image(match: re.Match) -> str:
        return image_fragment(match.group(1), match.group(2))

    text = re.sub(
        r"\[!\[([^\]]*)\]\(([^)]+)\)\]\(([^)]+)\)",
        replace_linked_image,
        text,
    )
    text = IMG_MD_RE.sub(lambda m: image_fragment(m.group(1), m.group(2)), text)

    def replace_link(match: re.Match) -> str:
        label, href = match.group(1), match.group(2)
        yt = YT_RE.search(href) or YT_RE.search(label)
        if yt:
            videos.append(yt.group(1))
            return stash(youtube_embed(yt.group(1), title))
        if VIDEO_RE.search(href) or href.startswith("/tag/"):
            return ""
        href = rewrite_href(href)
        if href in {"/blog/"} and "tag/" in match.group(2):
            return ""
        # Keep already-converted images that sat inside a markdown link.
        if re.search(r"@@TOKEN\d+@@", label):
            return label
        safe_label = html.escape(label)
        if href.startswith("http"):
            return stash(f'<a href="{html.escape(href)}" rel="noopener">{safe_label}</a>')
        return stash(f'<a href="{html.escape(href)}">{safe_label}</a>')

    text = LINK_MD_RE.sub(replace_link, text)

    blocks = []
    for raw_block in re.split(r"\n\s*\n", text):
        block = raw_block.strip()
        if not block:
            continue
        yt_ids = YT_RE.findall(block)
        leftover = YT_RE.sub("", block)
        leftover = VIDEO_RE.sub("", leftover)
        leftover = re.sub(r"\[Video URL\]\([^)]+\)", "", leftover)
        leftover = re.sub(r"\[Iframe URL\]\([^)]+\)", "", leftover)
        leftover = leftover.replace("[Video URL]", "").replace("[Iframe URL]", "").strip()
        for vid in yt_ids:
            videos.append(vid)
            blocks.append(youtube_embed(vid, title))
        if not leftover:
            continue
        if leftover.startswith("# "):
            heading = leftover[2:].strip()
            normalized_heading = re.sub(r"\s+", " ", heading).strip().lower()
            normalized_title = re.sub(r"\s+", " ", title).strip().lower()
            if normalized_heading != normalized_title:
                blocks.append(f"<h2>{html.escape(heading)}</h2>")
            continue
        # Restore stashed HTML after escaping the surrounding text.
        escaped_lines = []
        for line in leftover.splitlines():
            line = line.strip()
            if not line:
                continue
            escaped = html.escape(line)
            for key, fragment in tokens.items():
                escaped = escaped.replace(html.escape(key), fragment)
                escaped = escaped.replace(key, fragment)
            escaped_lines.append(escaped)
        if not escaped_lines:
            continue
        joined = "<br>\n".join(escaped_lines)
        if re.fullmatch(r"(?:<img\b[^>]*>|<div class=\"video-frame\">.*?</div>|\s|<br>)+", joined, re.S):
            blocks.append(joined)
        else:
            blocks.append(f"<p>{joined}</p>")
    # Deduplicate YouTube IDs while preserving order.
    seen = set()
    unique_videos = []
    for vid in videos:
        if vid not in seen:
            seen.add(vid)
            unique_videos.append(vid)
    return "\n".join(blocks), images, unique_videos


def format_date(value: str) -> str:
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value.replace("Z", ""))
        return dt.strftime("%B %-d, %Y")
    except ValueError:
        return value[:10]


def load_posts(image_map: dict) -> list[dict]:
    posts = []
    for path in sorted(MD_DIR.glob("*.md")):
        if path.name in SKIP_MD or path.name.startswith("page__") or path.name.startswith("author__"):
            continue
        if path.name.startswith("category__") or path.name.startswith("tag__"):
            continue
        if path.name.startswith("wp-posts-"):
            continue
        md = path.read_text(errors="replace")
        meta = parse_front(md)
        if meta.get("type") and meta["type"] != "post":
            continue
        slug = slug_from_source(meta.get("source", ""), path.stem)
        body = extract_section(
            md,
            "## Page content",
            ["## Published by", "## Comments and visitor feedback", "## Post navigation", "## Contact, booking"],
        )
        html_body, images, videos = content_to_html(body, image_map, fix_text(meta["title"]))
        excerpt = fix_text(meta.get("excerpt") or "")
        if not excerpt:
            plain = re.sub(r"<[^>]+>", " ", html_body)
            excerpt = re.sub(r"\s+", " ", plain).strip()[:220]
        posts.append(
            {
                "slug": slug,
                "title": fix_text(meta["title"]) or slug,
                "published": meta.get("published") or "",
                "excerpt": excerpt,
                "html": html_body,
                "images": images,
                "videos": videos,
                "source": meta.get("source") or "",
            }
        )
    posts.sort(key=lambda p: p["published"], reverse=True)
    return posts


def collect_videos(posts: list[dict]) -> list[dict]:
    seen = set()
    videos = []
    for post in posts:
        for vid in post["videos"]:
            if vid in seen:
                continue
            seen.add(vid)
            videos.append({"id": vid, "title": post["title"], "slug": post["slug"], "date": post["published"]})
    # Also scan markdown for any missed IDs.
    for path in MD_DIR.glob("*.md"):
        text = fix_text(path.read_text(errors="replace"))
        for vid in YT_RE.findall(text):
            if vid not in seen:
                seen.add(vid)
                videos.append({"id": vid, "title": "Savannah Fly video", "slug": "", "date": ""})
    return videos


def nav_html(current: str) -> str:
    items = []
    for href, label in NAV:
        current_attr = ' aria-current="page"' if href == current else ""
        items.append(f'<li><a href="{href}"{current_attr}>{label}</a></li>')
    return "\n".join(items)


def layout(title: str, description: str, current: str, body: str, extra_head: str = "") -> str:
    full_title = (
        "Savannah Fly Fishing Charters"
        if title == "Savannah Fly Fishing Charters"
        else f"{title} | Savannah Fly Fishing Charters"
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(full_title)}</title>
  <meta name="description" content="{html.escape(description)}">
  <meta name="theme-color" content="#1C3D5C">
  <link rel="icon" href="/favicon.ico" sizes="any">
  <link rel="icon" href="/favicon-32.png" type="image/png" sizes="32x32">
  <link rel="apple-touch-icon" href="/assets/img/brand/apple-touch-icon.png">
  <link rel="preload" href="/assets/fonts/font-3.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="/assets/fonts/font-5.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="/assets/css/fonts.css">
  <link rel="stylesheet" href="/assets/css/theme.css">
  <script src="/assets/js/site.js" defer></script>
  {extra_head}
</head>
<body>
  <a class="skip-link" href="#content">Skip to content</a>
  <header class="site-header">
    <div class="wrap nav-bar">
      <a class="brand" href="/" rel="home">
        <img src="/assets/img/brand/logo.png" width="168" height="114" alt="Savannah Fly Fishing Charters">
      </a>
      <button class="menu-toggle" type="button" aria-controls="site-nav" aria-expanded="false" aria-label="Menu">
        <span class="burger" aria-hidden="true"></span>
      </button>
      <nav id="site-nav" class="site-nav" aria-label="Primary">
        <ul class="nav-list">
          {nav_html(current)}
        </ul>
        <div class="nav-cta">
          <a class="btn btn-ghost" href="tel:{PHONE_TEL}">{PHONE_DISPLAY}</a>
          <a class="btn btn-green" href="/contact/">Book a Trip</a>
        </div>
      </nav>
    </div>
  </header>
  <main id="content">
    {body}
  </main>
  <section class="cta-band">
    <div class="wrap">
      <h2>Book a trip with Capt. Scott Wagner</h2>
      <p>Call {PHONE_DISPLAY} or email {EMAIL}. Half day $400. Full day $500.</p>
      <div class="actions">
        <a class="btn btn-green" href="tel:{PHONE_TEL}">Call {PHONE_DISPLAY}</a>
        <a class="btn btn-outline" href="mailto:{EMAIL}">Email Savannahfly@msn.com</a>
        <a class="btn btn-outline" href="/contact/">Contact form</a>
      </div>
    </div>
  </section>
  <footer class="site-footer">
    <div class="wrap footer-grid">
      <div>
        <h2>Savannah Fly Fishing Charters</h2>
        <p>Capt. Scott Wagner<br>Savannah, GA<br>Savannah, Tybee Island, Hilton Head, and Beaufort</p>
      </div>
      <div>
        <h2>Book a trip</h2>
        <p><a href="tel:{PHONE_TEL}">{PHONE_DISPLAY}</a><br>
        <a href="mailto:{EMAIL}">{EMAIL}</a><br>
        <a href="/trips/">Trips and rates</a></p>
      </div>
      <div>
        <h2>Explore</h2>
        <p><a href="/fishing-savannah/">Fishing Savannah</a><br>
        <a href="/gallery/">Gallery</a><br>
        <a href="/blog/">Fishing reports</a><br>
        <a href="/videos/">Videos</a></p>
      </div>
    </div>
    <div class="wrap footer-bottom">© {datetime.now().year} Savannah Fly Fishing Charters. Guided fly fishing and light tackle on the lowcountry coast.</div>
  </footer>
</body>
</html>
"""


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def gallery_items(image_map: dict) -> list[dict]:
    items = []
    seen = set()
    for item in image_map.get("gallery", []):
        if item.get("skip_gallery"):
            continue
        original = item["file"].split("_", 2)[-1].lower()
        key = original.replace("-scaled", "").replace("-1.", ".")
        # Drop near-duplicate reuploads of the same frame.
        stem = Path(original).stem.replace("-scaled", "")
        stem = re.sub(r"-1$", "", stem)
        if stem in seen:
            continue
        seen.add(stem)
        items.append(item)
    return items


def find_gallery(image_map: dict, prefix: str) -> dict | None:
    for item in image_map.get("gallery", []):
        if item["id"].startswith(prefix) or item["file"].startswith(prefix):
            return item
    return None


def post_card_image(post: dict, image_map: dict) -> str:
    for url in post["images"]:
        tag = blog_image_html(url, post["title"], image_map)
        if tag:
            return tag
    gallery = gallery_items(image_map)
    if gallery:
        item = gallery[hash(post["slug"]) % len(gallery)]
        return picture_html(item, post["title"], "(max-width: 800px) 100vw, 360px")
    return ""


def pager(page: int, pages: int, base: str) -> str:
    if pages <= 1:
        return ""
    bits = []
    if page > 1:
        prev = base if page == 2 else f"{base}page/{page-1}/"
        bits.append(f'<a href="{prev}">Previous</a>')
    for n in range(1, pages + 1):
        href = base if n == 1 else f"{base}page/{n}/"
        if n == page:
            bits.append(f'<span class="is-current">{n}</span>')
        elif n == 1 or n == pages or abs(n - page) <= 2:
            bits.append(f'<a href="{href}">{n}</a>')
        elif abs(n - page) == 3:
            bits.append("<span>…</span>")
    if page < pages:
        bits.append(f'<a href="{base}page/{page+1}/">Next</a>')
    return '<nav class="pager" aria-label="Blog pages">' + "".join(bits) + "</nav>"


def build_home(image_map: dict, posts: list[dict]) -> None:
    hero = find_gallery(image_map, "062_")
    marsh = find_gallery(image_map, "025_")
    boat = find_gallery(image_map, "010_")
    scott = find_gallery(image_map, "006_")
    release = find_gallery(image_map, "047_")
    family = find_gallery(image_map, "020_")
    latest = posts[:3]
    gallery = gallery_items(image_map)[:8]
    hero_img = picture_html(hero, "Angler casting at sunset over a lowcountry marsh", "100vw", eager=True) if hero else ""
    reports = []
    for post in latest:
        reports.append(
            f"""<article class="report-card">
              <a href="/{html.escape(post['slug'])}/">{post_card_image(post, image_map)}</a>
              <div class="card-body">
                <p class="post-meta">{html.escape(format_date(post['published']))}</p>
                <h3><a href="/{html.escape(post['slug'])}/">{html.escape(post['title'])}</a></h3>
                <p class="muted">{html.escape(post['excerpt'][:160])}</p>
              </div>
            </article>"""
        )
    gallery_html = []
    for item in gallery:
        gallery_html.append(
            f'<a href="/gallery/">{picture_html(item, "Photo from a recent Savannah Fly trip", "(max-width: 720px) 50vw, 25vw")}</a>'
        )
    body = f"""
    <section class="hero">
      <div class="hero-media">{hero_img}</div>
      <div class="wrap hero-inner">
        <p class="kicker">Savannah · Tybee · Hilton Head · Beaufort</p>
        <h1>Shallow water fly fishing on the lowcountry coast</h1>
        <p>Guided fly fishing and sight fishing with Capt. Scott Wagner. Half day $400. Full day $500. Call {PHONE_DISPLAY}.</p>
        <div class="hero-actions">
          <a class="btn btn-green" href="/contact/">Book a Trip</a>
          <a class="btn btn-outline" href="tel:{PHONE_TEL}">Call {PHONE_DISPLAY}</a>
        </div>
      </div>
    </section>
    <section class="section">
      <div class="wrap">
        <div class="stats">
          <div class="stat"><strong>Half day $400</strong><span>4 to 6 hours</span></div>
          <div class="stat"><strong>Full day $500</strong><span>8+ hours</span></div>
          <div class="stat"><strong>Fly and light tackle</strong><span>Sight fishing when conditions allow</span></div>
          <div class="stat"><strong>Savannah, GA</strong><span>Tybee, Hilton Head, Beaufort</span></div>
        </div>
      </div>
    </section>
    <section class="section section-alt">
      <div class="wrap split">
        <div>
          <p class="kicker">The fishery</p>
          <h2>Redfish, tarpon, and skinny water around Savannah</h2>
          <p class="lede">Capt. Scott fishes Savannah, Tybee Island, Hilton Head, and Beaufort. Most days are built around shallow-water sight fishing, with light tackle spinning available when wind makes the fly rod tough.</p>
          <div class="actions">
            <a class="btn btn-navy" href="/fishing-savannah/">Fishing Savannah</a>
            <a class="btn btn-ghost" href="/trips/">Trips and rates</a>
          </div>
        </div>
        <div>{picture_html(marsh, "Angler casting along a lowcountry marsh creek", "(max-width: 800px) 100vw, 520px") if marsh else ""}</div>
      </div>
    </section>
    <section class="section">
      <div class="wrap">
        <div class="section-head">
          <div>
            <p class="kicker">Trips</p>
            <h2>Half day and full day charters</h2>
          </div>
          <a href="/trips/">See rates</a>
        </div>
        <div class="rate-grid">
          <article class="rate-card">
            <p class="meta">Half day</p>
            <p class="price">$400</p>
            <p>4 to 6 hours. Capt. Scott notes that 4 hours is not long enough to fish, and half days often run long.</p>
            <a class="btn btn-green" href="/contact/">Book a Trip</a>
          </article>
          <article class="rate-card">
            <p class="meta">Full day</p>
            <p class="price">$500</p>
            <p>8+ hours. A full day on the water around Savannah, Tybee, Hilton Head, or Beaufort.</p>
            <a class="btn btn-green" href="/contact/">Book a Trip</a>
          </article>
        </div>
      </div>
    </section>
    <section class="section section-alt">
      <div class="wrap split">
        <div>{picture_html(scott, "Capt. Scott Wagner with a redfish on the boat", "(max-width: 800px) 100vw, 520px") if scott else ""}</div>
        <div>
          <p class="kicker">Your guide</p>
          <h2>Capt. Scott Wagner</h2>
          <p class="lede">Scott’s bio says he has fly fished Hilton Head, Savannah, and Beaufort for 30 years and guided full time for 25 years. He looks for water where fish are easier to fool, and he keeps clients out longer than a short hop to a crowded flat.</p>
          <div class="actions">
            <a class="btn btn-navy" href="/about/">About Capt. Scott</a>
          </div>
        </div>
      </div>
    </section>
    <section class="section">
      <div class="wrap">
        <div class="section-head">
          <div>
            <p class="kicker">From the boat</p>
            <h2>Latest fishing reports</h2>
          </div>
          <a href="/blog/">All reports</a>
        </div>
        <div class="report-grid">{''.join(reports)}</div>
      </div>
    </section>
    <section class="section section-alt">
      <div class="wrap">
        <div class="section-head">
          <div>
            <p class="kicker">Recent trips</p>
            <h2>Photos from 2025 and 2026</h2>
          </div>
          <a href="/gallery/">Open gallery</a>
        </div>
        <div class="gallery-grid">{''.join(gallery_html)}</div>
      </div>
    </section>
    """
    write(
        ROOT / "index.html",
        layout(
            "Savannah Fly Fishing Charters",
            "Guided fly fishing and shallow-water sight fishing with Capt. Scott Wagner in Savannah, Tybee Island, Hilton Head, and Beaufort. Call 912-308-3700.",
            "/",
            body,
        ),
    )


def build_trips(image_map: dict) -> None:
    photo = find_gallery(image_map, "047_") or find_gallery(image_map, "010_")
    body = f"""
    <section class="page-hero">
      <div class="wrap">
        <p class="kicker">Trips and rates</p>
        <h1>You will not feel like you wasted money</h1>
        <p class="lede">Guided fly fishing and shallow-water sight fishing, with light tackle when the wind calls for it. Book by phone, email, or the contact form.</p>
      </div>
    </section>
    <section class="section">
      <div class="wrap rate-grid">
        <article class="rate-card">
          <p class="meta">Half day</p>
          <p class="price">$400</p>
          <p>4 to 6 hours. From the rates page: “4 hours just isn’t long enough to fish. You will not find guide that will keep you out longer for a lower price.”</p>
        </article>
        <article class="rate-card">
          <p class="meta">Full day</p>
          <p class="price">$500</p>
          <p>8+ hours. From the rates page: “you will be tired by the time we toss in the towel.”</p>
        </article>
      </div>
    </section>
    <section class="section section-alt">
      <div class="wrap split">
        <div>
          <h2>What a trip is built around</h2>
          <div class="prose">
            <p>Capt. Scott guides fly fishing and shallow-water sight fishing around Savannah, Tybee Island, Hilton Head, and Beaufort. Light-tackle spinning with artificial lures is also used, particularly when it is windy.</p>
            <p>From his bio: “What you will not get from me in a charter, is a quick ride to the nearest beat up flats and back at the dock in exactly in 4hours. My half days run long, because 4 hours is just not long enough to fish. You will get a quality fishing trip to areas that the fish are easier to fool.”</p>
            <p>Booking is by phone at <a href="tel:{PHONE_TEL}">{PHONE_DISPLAY}</a>, email at <a href="mailto:{EMAIL}">{EMAIL}</a>, or the contact form. No online checkout is published.</p>
          </div>
          <div class="actions">
            <a class="btn btn-green" href="tel:{PHONE_TEL}">Call to book</a>
            <a class="btn btn-ghost" href="/contact/">Book a Trip</a>
          </div>
        </div>
        <div>{picture_html(photo, "Angler releasing a redfish beside the boat", "(max-width: 800px) 100vw, 520px") if photo else ""}</div>
      </div>
    </section>
    """
    write(
        ROOT / "trips" / "index.html",
        layout(
            "Trips and Rates",
            "Half day $400 for 4 to 6 hours. Full day $500 for 8+ hours. Guided fly fishing with Capt. Scott Wagner. Call 912-308-3700.",
            "/trips/",
            body,
        ),
    )


def build_fishing(image_map: dict) -> None:
    marsh = find_gallery(image_map, "025_")
    red = find_gallery(image_map, "008_")
    body = f"""
    <section class="page-hero">
      <div class="wrap">
        <p class="kicker">The lowcountry</p>
        <h1>Fishing Savannah</h1>
        <p class="lede">Species, waters, and seasons drawn from Capt. Scott Wagner’s own reports and bio. The fish move with tide, wind, and water temperature, so a day on the water is planned around what is actually showing.</p>
      </div>
    </section>
    <section class="section">
      <div class="wrap split">
        <div>
          <h2>Waters</h2>
          <div class="prose">
            <p>Trips cover waters around Savannah, Tybee Island, Hilton Head, and Beaufort, plus the wider Georgia and South Carolina coast. Scott’s reports also name Turtle Island, Little Tybee, and the Wright River rice canals as places he fishes for redfish and trout.</p>
            <p>The work is shallow-water sight fishing: marsh edges, oyster bars, and skinny water where fish can be seen before the cast.</p>
          </div>
        </div>
        <div>{picture_html(marsh, "Marsh creek on the lowcountry coast", "(max-width: 800px) 100vw, 520px") if marsh else ""}</div>
      </div>
    </section>
    <section class="section section-alt">
      <div class="wrap">
        <div class="section-head"><div><p class="kicker">Species</p><h2>What shows up in the reports</h2></div></div>
        <div class="species-grid">
          <article class="species-card"><div class="card-body"><h3>Redfish</h3><p>The most frequent target in Scott’s reports, including tailing fish in inches of water and bull reds on windy days.</p></div></article>
          <article class="species-card"><div class="card-body"><h3>Tarpon</h3><p>Summer reports track tarpon settling in, crashing bait, and getting ready for the swim south in September.</p></div></article>
          <article class="species-card"><div class="card-body"><h3>Trout</h3><p>Cooler months and the Wright River show up in reports of trout, including fish taken upriver in the rice canals.</p></div></article>
          <article class="species-card"><div class="card-body"><h3>Jacks</h3><p>Scott has called big jacks on poppers some of the best topwater fishing around Savannah and Hilton Head.</p></div></article>
          <article class="species-card"><div class="card-body"><h3>Cobia</h3><p>Spring and early summer reports mention cobia along the beach and Broad River.</p></div></article>
          <article class="species-card"><div class="card-body"><h3>Stripers, albies, and more</h3><p>Fall and winter reports mention stripers busting on top. When the ocean is calm, albies show off the beaches. The bio also lists permit and bonefish from guiding beyond the local fishery.</p></div></article>
        </div>
      </div>
    </section>
    <section class="section">
      <div class="wrap split">
        <div>{picture_html(red, "Angler holding a redfish on a marsh flat", "(max-width: 800px) 100vw, 520px") if red else ""}</div>
        <div>
          <h2>Seasons, in Scott’s words</h2>
          <div class="prose">
            <p>September is “without doubt my fav time to fish the low country. The red fish are chewing good, tarpon are getting ready for the big swim south and jacks have been at it as well.”</p>
            <p>Summer reports talk about tarpon, jacks, and reds sharing the same stretch of water, with albies outside when the ocean lays down.</p>
            <p>Fall and winter reports turn to clear water, hungry reds, and stripers. In February 2026 he wrote from a Tybee trip: “Ya have to love clear water and sunny skies.”</p>
            <p>Wind changes the plan. After a 15 mph northeast day he wrote that spinning reels still have a place: “To tell ya the truth I rather enjoy the spinning reels when it’s called for.”</p>
          </div>
        </div>
      </div>
    </section>
    """
    write(
        ROOT / "fishing-savannah" / "index.html",
        layout(
            "Fishing Savannah",
            "Redfish, tarpon, trout, jacks, cobia, and stripers around Savannah, Tybee Island, Hilton Head, and Beaufort with Capt. Scott Wagner.",
            "/fishing-savannah/",
            body,
        ),
    )


def build_about(image_map: dict) -> None:
    scott = find_gallery(image_map, "006_")
    body = f"""
    <section class="page-hero">
      <div class="wrap">
        <p class="kicker">Your guide</p>
        <h1>Capt. Scott Wagner</h1>
        <p class="lede">Savannah Fly Fishing Charters. Savannah, GA.</p>
      </div>
    </section>
    <section class="section">
      <div class="wrap split">
        <div>{picture_html(scott, "Capt. Scott Wagner holding a redfish", "(max-width: 800px) 100vw, 520px") if scott else ""}</div>
        <div class="prose">
          <p>I have been Fly Fishing Hilton Head, Savannah and Beaufort for 30 years and Full Time Guide for 25 years. My experience goes far beyond chasing red fish. I have guided through out the southeast, including Alaska, and the Bahamas. Putting people on tarpon, reds, permit, bonefish, cobia, and jacks and many other species. This has helped me understand what works and what doesn’t work fishing.</p>
          <p>What you will not get from me in a charter, is a quick ride to the nearest beat up flats and back at the dock in exactly in 4hours. My half days run long, because 4 hours is just not long enough to fish. You will get a quality fishing trip to areas that the fish are easier to fool. This is because I pride myself on finding and fishing new areas. Just seeing fish and saying they just will not eat is not in my vocabulary.</p>
          <p>I have been the only guide in the area to put customers on Tarpon and Bull Reds consistently using fly equipment. If you are looking for a guide in Georgia and Hilton head, Beaufort, that can put you on a fish of a lifetime, and have some fun doing it, Call Me.</p>
          <p>The author note on the fishing reports adds that he has been instrumental in developing shallow water sight casting in Georgia and South Carolina and was the first to introduce tarpon fishing on fly rod to South Carolina and Georgia.</p>
        </div>
      </div>
    </section>
    <section class="section section-alt">
      <div class="wrap">
        <h2>Tournament wins</h2>
        <ul class="tourney">
          <li>Redbone 2004 Fly Division Champ</li>
          <li>Redbone 2005 Fly Division Champ</li>
          <li>Redbone 2009 Fly Division Champ</li>
          <li>Redbone 2010 Top Rod, Artificial Champ., and fly division champ</li>
          <li>Redbone 2011 Team Runner up Grand Champ.</li>
          <li>Redbone 2014 Fly Division Champ</li>
        </ul>
      </div>
    </section>
    <section class="section">
      <div class="wrap">
        <h2>Notes from the bio page</h2>
        <p class="lede">These comments were published on Capt. Scott’s bio page.</p>
        <div class="quote-list">
          <blockquote class="quote">
            <p>Great guide. Scott knows fly fishing and the watershed environment. Provided exciting angling and a terrific experience. One of the best!</p>
            <cite>Adolph “Dolph” Greenberg, October 2022</cite>
          </blockquote>
          <blockquote class="quote">
            <p>Scott took my girlfriend and i out to get my first redfish and he delivered. i appreciate how hard he worked to find the fish. the knowledge he has will impress the most experienced of fisherman. It was extremely grateful of him to offer up a extra coat to my girlfriend for the cold ride in. I would recommend him to anyone visiting the Savannah area</p>
            <cite>kevin, January 2024</cite>
          </blockquote>
        </div>
      </div>
    </section>
    """
    write(
        ROOT / "about" / "index.html",
        layout(
            "About Capt. Scott Wagner",
            "Capt. Scott Wagner has fly fished Hilton Head, Savannah, and Beaufort for 30 years and guided full time for 25 years.",
            "/about/",
            body,
        ),
    )


def build_gallery(image_map: dict) -> None:
    items = gallery_items(image_map)
    figures = []
    for item in items:
        alt = "Photo from a Savannah Fly Fishing Charters trip"
        figures.append(
            f"<figure>{picture_html(item, alt, '(max-width: 720px) 50vw, 25vw')}</figure>"
        )
    body = f"""
    <section class="page-hero">
      <div class="wrap">
        <p class="kicker">From the boat</p>
        <h1>Gallery</h1>
        <p class="lede">The newest photos from Capt. Scott’s trips, February 2025 through December 2026. These are his pictures from the water around Savannah and the lowcountry coast.</p>
      </div>
    </section>
    <section class="section">
      <div class="wrap">
        <div class="gallery-grid">{''.join(figures)}</div>
      </div>
    </section>
    """
    write(
        ROOT / "gallery" / "index.html",
        layout(
            "Gallery",
            "Recent photos from Savannah Fly Fishing Charters trips with Capt. Scott Wagner.",
            "/gallery/",
            body,
        ),
    )


def build_videos(videos: list[dict]) -> None:
    cards = []
    for video in videos:
        link = f'<p><a href="/{html.escape(video["slug"])}/">Read the report</a></p>' if video.get("slug") else ""
        cards.append(
            f"""<article class="video-card">
              {youtube_embed(video['id'], video['title'])}
              <div class="card-body">
                <h3>{html.escape(video['title'])}</h3>
                {link}
              </div>
            </article>"""
        )
    body = f"""
    <section class="page-hero">
      <div class="wrap">
        <p class="kicker">On the water</p>
        <h1>Videos</h1>
        <p class="lede">YouTube clips from Savannah Fly reports. Scott has also pointed visitors to his YouTube channel, Savannah fly.</p>
      </div>
    </section>
    <section class="section">
      <div class="wrap">
        <div class="video-grid">{''.join(cards) if cards else '<p>No YouTube embeds were found in the source reports.</p>'}</div>
      </div>
    </section>
    """
    write(
        ROOT / "videos" / "index.html",
        layout(
            "Videos",
            "YouTube videos from Savannah Fly Fishing Charters and Capt. Scott Wagner.",
            "/videos/",
            body,
        ),
    )


def build_contact(image_map: dict) -> None:
    photo = find_gallery(image_map, "020_") or find_gallery(image_map, "010_")
    body = f"""
    <section class="page-hero">
      <div class="wrap">
        <p class="kicker">Book a trip</p>
        <h1>Contact</h1>
        <p class="lede">Call, email, or send a note. Capt. Scott Wagner, Savannah, GA.</p>
      </div>
    </section>
    <section class="section">
      <div class="wrap contact-layout">
        <div class="contact-card">
          <h2>Reach Capt. Scott</h2>
          <p><strong>Phone</strong><br><a href="tel:{PHONE_TEL}">{PHONE_DISPLAY}</a></p>
          <p><strong>Email</strong><br><a href="mailto:{EMAIL}">{EMAIL}</a></p>
          <p><strong>Guide</strong><br>Capt. Scott Wagner</p>
          <p><strong>Location</strong><br>Savannah, GA</p>
          <p>Fishing waters include Savannah, Tybee Island, Hilton Head, and Beaufort.</p>
          <div class="actions">
            <a class="btn btn-green" href="tel:{PHONE_TEL}">Call {PHONE_DISPLAY}</a>
            <a class="btn btn-ghost" href="mailto:{EMAIL}">Email</a>
          </div>
          <div style="margin-top:1.2rem">{picture_html(photo, "Clients with a redfish on a Savannah Fly trip", "(max-width: 800px) 100vw, 480px") if photo else ""}</div>
        </div>
        <div class="contact-card">
          <h2>Trip inquiry</h2>
          <p class="muted">This form opens your email app with the note addressed to {EMAIL}. You can also call.</p>
          <form class="contact-form" data-contact-form>
            <label>Name <input name="name" autocomplete="name" required></label>
            <label>Phone <input name="phone" type="tel" autocomplete="tel"></label>
            <label>Email <input name="email" type="email" autocomplete="email" required></label>
            <label>Message <textarea name="message" required placeholder="Dates, party size, fly or light tackle"></textarea></label>
            <button class="btn btn-navy" type="submit">Send email</button>
          </form>
        </div>
      </div>
    </section>
    """
    write(
        ROOT / "contact" / "index.html",
        layout(
            "Contact",
            "Book a Savannah fly fishing trip with Capt. Scott Wagner. Call 912-308-3700 or email Savannahfly@msn.com.",
            "/contact/",
            body,
        ),
    )


def build_blog(posts: list[dict], image_map: dict) -> None:
    pages = max(1, (len(posts) + POSTS_PER_PAGE - 1) // POSTS_PER_PAGE)
    for page in range(1, pages + 1):
        chunk = posts[(page - 1) * POSTS_PER_PAGE : page * POSTS_PER_PAGE]
        items = []
        for post in chunk:
            items.append(
                f"""<article class="blog-item">
                  <a href="/{html.escape(post['slug'])}/">{post_card_image(post, image_map)}</a>
                  <div class="card-body">
                    <p class="post-meta">{html.escape(format_date(post['published']))}</p>
                    <h2><a href="/{html.escape(post['slug'])}/">{html.escape(post['title'])}</a></h2>
                    <p class="muted">{html.escape(post['excerpt'][:200])}</p>
                    <p><a href="/{html.escape(post['slug'])}/">Read the report</a></p>
                  </div>
                </article>"""
            )
        body = f"""
        <section class="page-hero">
          <div class="wrap">
            <p class="kicker">Fishing reports</p>
            <h1>Blog</h1>
            <p class="lede">{len(posts)} reports from Capt. Scott Wagner, newest first.</p>
          </div>
        </section>
        <section class="section">
          <div class="wrap">
            <div class="blog-list">{''.join(items)}</div>
            {pager(page, pages, "/blog/")}
          </div>
        </section>
        """
        out = ROOT / "blog" / "index.html" if page == 1 else ROOT / "blog" / "page" / str(page) / "index.html"
        write(
            out,
            layout(
                "Fishing Reports" if page == 1 else f"Fishing Reports, page {page}",
                "Fishing reports from Capt. Scott Wagner and Savannah Fly Fishing Charters.",
                "/blog/",
                body,
            ),
        )


def build_posts(posts: list[dict], image_map: dict) -> None:
    reserved = {
        "trips",
        "fishing-savannah",
        "about",
        "gallery",
        "videos",
        "blog",
        "contact",
        "assets",
        "source",
        "scripts",
    }
    for i, post in enumerate(posts):
        slug = post["slug"]
        if slug in reserved:
            slug = f"{slug}-report"
            post["slug"] = slug
        prev_link = ""
        next_link = ""
        if i + 1 < len(posts):
            older = posts[i + 1]
            prev_link = f'<a href="/{html.escape(older["slug"])}/">Older: {html.escape(older["title"])}</a>'
        if i > 0:
            newer = posts[i - 1]
            next_link = f'<a href="/{html.escape(newer["slug"])}/">Newer: {html.escape(newer["title"])}</a>'
        content = post["html"] or "<p>This report was published as photos or video from the day on the water.</p>"
        body = f"""
        <article class="section">
          <div class="wrap prose">
            <p class="kicker">Fishing report</p>
            <h1>{html.escape(post['title'])}</h1>
            <p class="post-meta">{html.escape(format_date(post['published']))} · Capt. Scott Wagner</p>
            {content}
            <p><a href="/blog/">Back to all reports</a></p>
            <p>{next_link}<br>{prev_link}</p>
          </div>
        </article>
        """
        write(
            ROOT / slug / "index.html",
            layout(
                post["title"],
                post["excerpt"][:160] or post["title"],
                "/blog/",
                body,
            ),
        )


def build_redirects() -> None:
    write(
        ROOT / "_redirects",
        """/rates-2 /trips/ 301
/rates-2/ /trips/ 301
/capt-scott-wagner-bio /about/ 301
/capt-scott-wagner-bio/ /about/ 301
/fly-fishing-savannah-ga /fishing-savannah/ 301
/fly-fishing-savannah-ga/ /fishing-savannah/ 301
/surfing-georgia-coast-not-tybee /about/ 301
/surfing-georgia-coast-not-tybee/ /about/ 301
""",
    )
    write(
        ROOT / "404.html",
        layout(
            "Page not found",
            "That page is not on the Savannah Fly site.",
            "/",
            """
            <section class="page-hero"><div class="wrap">
              <h1>Page not found</h1>
              <p class="lede">The page may have moved. Try the fishing reports, gallery, or contact Capt. Scott.</p>
              <div class="actions">
                <a class="btn btn-navy" href="/">Home</a>
                <a class="btn btn-ghost" href="/blog/">Blog</a>
                <a class="btn btn-green" href="/contact/">Book a Trip</a>
              </div>
            </div></section>
            """,
        ),
    )


def build_sitemap(posts: list[dict]) -> None:
    urls = [
        "/",
        "/trips/",
        "/fishing-savannah/",
        "/about/",
        "/gallery/",
        "/videos/",
        "/blog/",
        "/contact/",
    ]
    pages = max(1, (len(posts) + POSTS_PER_PAGE - 1) // POSTS_PER_PAGE)
    for n in range(2, pages + 1):
        urls.append(f"/blog/page/{n}/")
    for post in posts:
        urls.append(f"/{post['slug']}/")
    body = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for url in urls:
        body.append(f"  <url><loc>https://savannahfly.com{url}</loc></url>")
    body.append("</urlset>\n")
    write(ROOT / "sitemap.xml", "\n".join(body))
    write(ROOT / "robots.txt", "User-agent: *\nAllow: /\nSitemap: https://savannahfly.com/sitemap.xml\n")


def clean_generated() -> None:
    keep = {
        ".git",
        "source",
        "scripts",
        "assets",
        "README.md",
        ".gitignore",
        ".cache",
    }
    for path in ROOT.iterdir():
        if path.name in keep:
            continue
        if path.is_dir() and path.name not in {"assets"}:
            # Remove previously generated page folders, but not source/scripts/assets.
            if path.name.startswith("."):
                continue
            shutil.rmtree(path)
        elif path.is_file() and path.suffix in {".html", ".xml", ".txt"}:
            path.unlink()
        elif path.name in {"_redirects", "favicon.ico", "favicon-32.png"}:
            continue


def main() -> None:
    image_map = load_map()
    if not image_map.get("gallery"):
        raise SystemExit("Image map missing. Run scripts/prepare_images.py first.")
    posts = load_posts(image_map)
    videos = collect_videos(posts)
    print(f"Loaded {len(posts)} posts and {len(videos)} YouTube videos")
    # Remove old generated HTML folders except protected ones.
    for path in list(ROOT.iterdir()):
        if path.name in {".git", "source", "scripts", "assets", "README.md", ".gitignore", ".cache"}:
            continue
        if path.is_dir():
            shutil.rmtree(path)
        elif path.suffix in {".html", ".xml"} or path.name in {"robots.txt", "_redirects", "sitemap.xml"}:
            path.unlink()
    build_home(image_map, posts)
    build_trips(image_map)
    build_fishing(image_map)
    build_about(image_map)
    build_gallery(image_map)
    build_videos(videos)
    build_contact(image_map)
    build_blog(posts, image_map)
    build_posts(posts, image_map)
    build_redirects()
    build_sitemap(posts)
    print("Site generated at repo root")


if __name__ == "__main__":
    main()
