#!/usr/bin/env python3
"""Download and optimize images used by the Savannah Fly static site."""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source" / "savannahfly-source"
NEWEST = SOURCE / "images" / "newest"
LOGO_SRC = SOURCE / "logos" / "4E41C880-86C2-476C-8C8E-DC4D8B1B458A-scaled.jpeg"
GALLERY_DIR = ROOT / "assets" / "img" / "gallery"
BLOG_DIR = ROOT / "assets" / "img" / "blog"
BRAND_DIR = ROOT / "assets" / "img" / "brand"
CACHE_DIR = ROOT / ".cache" / "downloads"
MAP_PATH = ROOT / "assets" / "img" / "image-map.json"

UA = "Mozilla/5.0 (compatible; SavannahFlyRebuild/1.0)"
IMG_URL_RE = re.compile(
    r"https?://(?:www\.)?savannahfly\.com(?:%20|\s)?/wp-content/uploads/[^)\s\"'<>]+",
    re.I,
)
SIZE_SUFFIX_RE = re.compile(
    r"-\d+x\d+(?=\.(?:jpe?g|png|gif|webp|bmp|jpeg)$)", re.I
)

# Cutouts, near-black frames, and tiny leftovers from the newest 100.
SKIP_GALLERY_PREFIXES = {
    "082_",
    "083_",
    "090_",
    "094_",
    "095_",
    "096_",
    "097_",
    "098_",
    "099_",
    "100_",
}

GALLERY_SIZES = (640, 1200, 2000)
BLOG_SIZES = (720, 1280)


def ensure_dirs() -> None:
    for path in (GALLERY_DIR, BLOG_DIR, BRAND_DIR, CACHE_DIR):
        path.mkdir(parents=True, exist_ok=True)


def original_url(url: str) -> str:
    url = unquote(url.strip().rstrip(".,;\"'"))
    url = url.replace("\\_", "_").replace("%20", "").replace(" ", "")
    url = url.replace("https://savannahfly.com /", "https://savannahfly.com/")
    url = SIZE_SUFFIX_RE.sub("", url)
    return url


def slug_from_url(url: str) -> str:
    path = urlparse(url).path
    name = Path(path).name
    stem = Path(name).stem
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-")[:60] or "image"
    return f"{safe}-{digest}"


def open_image(data: bytes) -> Image.Image:
    im = Image.open(BytesIO(data))
    im = ImageOps.exif_transpose(im)
    if im.mode in ("P", "LA"):
        im = im.convert("RGBA")
    elif im.mode == "RGBA":
        pass
    elif im.mode != "RGB":
        im = im.convert("RGB")
    return im


def save_webp(im: Image.Image, dest: Path, max_edge: int, quality: int) -> tuple[int, int]:
    work = im.copy()
    w, h = work.size
    scale = min(1.0, max_edge / max(w, h))
    if scale < 1.0:
        work = work.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    save_kwargs = {"format": "WEBP", "quality": quality, "method": 4}
    if work.mode == "RGBA":
        work.save(dest, **save_kwargs)
    else:
        work.convert("RGB").save(dest, **save_kwargs)
    return work.size


def process_logo() -> None:
    im = Image.open(LOGO_SRC).convert("RGBA")
    pixels = im.getdata()
    new = []
    for r, g, b, a in pixels:
        if r > 245 and g > 245 and b > 245:
            new.append((r, g, b, 0))
        else:
            new.append((r, g, b, a))
    im.putdata(new)
    # Trim transparent margins.
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    im.save(BRAND_DIR / "logo.png", "PNG")
    # Favicon from the reel end of the mark.
    fav = im.copy()
    fav.thumbnail((180, 180), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (180, 180), (255, 255, 255, 0))
    x = (180 - fav.size[0]) // 2
    y = (180 - fav.size[1]) // 2
    canvas.paste(fav, (x, y), fav)
    canvas.save(BRAND_DIR / "apple-touch-icon.png", "PNG")
    canvas.resize((32, 32), Image.Resampling.LANCZOS).save(ROOT / "favicon-32.png", "PNG")
    canvas.resize((32, 32), Image.Resampling.LANCZOS).save(ROOT / "favicon.ico", "ICO")


def newest_local_index() -> dict[str, Path]:
    index = {}
    if not NEWEST.exists():
        return index
    for path in NEWEST.iterdir():
        if not path.is_file():
            continue
        # 001_2026-12-01_FILENAME.ext
        parts = path.name.split("_", 2)
        original_name = parts[2] if len(parts) == 3 else path.name
        index[original_name.lower()] = path
        index[path.name.lower()] = path
    return index


def optimize_gallery() -> list[dict]:
    items = []
    files = sorted(p for p in NEWEST.iterdir() if p.is_file())
    for path in files:
        skip = any(path.name.startswith(prefix) for prefix in SKIP_GALLERY_PREFIXES)
        data = path.read_bytes()
        try:
            im = open_image(data)
        except Exception as exc:
            print(f"skip unreadable {path.name}: {exc}")
            continue
        stem = path.stem
        variants = {}
        for size in GALLERY_SIZES:
            dest = GALLERY_DIR / f"{stem}-{size}.webp"
            w, h = save_webp(im, dest, size, 76 if size >= 1200 else 72)
            variants[str(size)] = {
                "src": f"/assets/img/gallery/{dest.name}",
                "width": w,
                "height": h,
            }
        items.append(
            {
                "id": stem,
                "file": path.name,
                "date": path.name.split("_")[1] if "_" in path.name else "",
                "skip_gallery": skip,
                "width": im.size[0],
                "height": im.size[1],
                "variants": variants,
            }
        )
        print(f"gallery {path.name}")
    return items


def collect_blog_urls() -> list[str]:
    urls = set()
    md_dir = SOURCE / "markdown"
    for md in md_dir.glob("*.md"):
        text = md.read_text(errors="replace")
        for match in IMG_URL_RE.findall(text):
            if re.search(r"\.(jpe?g|png|gif|webp|bmp|jpeg)$", match, re.I):
                urls.add(original_url(match))
    return sorted(urls)


def download(url: str) -> bytes | None:
    cache_name = hashlib.sha1(url.encode("utf-8")).hexdigest()
    cache_path = CACHE_DIR / cache_name
    if cache_path.exists() and cache_path.stat().st_size > 0:
        return cache_path.read_bytes()
    req = Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as resp:
                data = resp.read()
            if data:
                cache_path.write_bytes(data)
                return data
        except Exception:
            time.sleep(0.6 * (attempt + 1))
    return None


def local_bytes_for_url(url: str, local_index: dict[str, Path]) -> bytes | None:
    name = Path(urlparse(url).path).name.lower()
    path = local_index.get(name)
    if path and path.exists():
        return path.read_bytes()
    # Try without -scaled
    alt = name.replace("-scaled", "")
    path = local_index.get(alt)
    if path and path.exists():
        return path.read_bytes()
    return None


def process_blog_image(url: str, local_index: dict[str, Path]) -> dict | None:
    data = local_bytes_for_url(url, local_index) or download(url)
    if not data:
        # Try the -scaled original WordPress sometimes stores.
        parsed = urlparse(url)
        stem = Path(parsed.path).stem
        suffix = Path(parsed.path).suffix
        if not stem.endswith("-scaled"):
            scaled = url[: -len(Path(parsed.path).name)] + f"{stem}-scaled{suffix}"
            data = download(scaled)
    if not data:
        return None
    try:
        im = open_image(data)
    except Exception:
        return None
    slug = slug_from_url(url)
    variants = {}
    for size in BLOG_SIZES:
        dest = BLOG_DIR / f"{slug}-{size}.webp"
        if not dest.exists():
            w, h = save_webp(im, dest, size, 74 if size >= 1280 else 70)
        else:
            with Image.open(dest) as existing:
                w, h = existing.size
        variants[str(size)] = {
            "src": f"/assets/img/blog/{dest.name}",
            "width": w,
            "height": h,
        }
    return {
        "url": url,
        "slug": slug,
        "width": im.size[0],
        "height": im.size[1],
        "variants": variants,
    }


def main() -> int:
    ensure_dirs()
    print("Processing logo...")
    process_logo()
    print("Optimizing newest gallery photos...")
    gallery = optimize_gallery()
    local_index = newest_local_index()
    urls = collect_blog_urls()
    print(f"Downloading/optimizing {len(urls)} blog images...")
    blog = {}
    failed = []
    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = {pool.submit(process_blog_image, url, local_index): url for url in urls}
        done = 0
        for fut in as_completed(futures):
            url = futures[fut]
            done += 1
            try:
                result = fut.result()
            except Exception as exc:
                failed.append({"url": url, "error": str(exc)})
                result = None
            if result:
                blog[url] = result
            else:
                failed.append({"url": url, "error": "download or decode failed"})
            if done % 50 == 0 or done == len(urls):
                print(f"  {done}/{len(urls)} processed, {len(blog)} ok, {len(failed)} failed")
    mapping = {"gallery": gallery, "blog": blog, "failed": failed}
    MAP_PATH.write_text(json.dumps(mapping, indent=2))
    print(f"Wrote {MAP_PATH}")
    print(f"Gallery items: {len(gallery)}; blog images: {len(blog)}; failed: {len(failed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
