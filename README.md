# Savannah Fly Fishing Charters

Draft rebuild of [savannahfly.com](https://savannahfly.com) for Capt. Scott Wagner, Savannah, GA.

This is a static site. Cloudflare can serve it with **no build step**.

Preview: [https://savannahfly.nicholas-hallusmc.workers.dev](https://savannahfly.nicholas-hallusmc.workers.dev)

## Cloudflare Pages

| Setting | Value |
|---|---|
| Production branch | `main` |
| Framework preset | None |
| Build command | *(leave empty)* |
| Build output directory | `/` (repo root) |
| Root directory | `/` |

The generated HTML, CSS, JS, and optimized images live at the repo root. If Pages is already set to deploy the repository root, it will serve `index.html` as-is.

The connected Cloudflare project for this repo is Workers Builds (`savannahfly`). A push to `main` deploys that project from the repository root with an empty build command.

## Pages on the site

- Home `/`
- Trips and Rates `/trips/`
- Fishing Savannah `/fishing-savannah/`
- About Capt. Scott `/about/`
- Gallery `/gallery/`
- Videos `/videos/`
- Blog `/blog/` (584 migrated reports, newest first, paginated)
- Contact `/contact/`

Old WordPress report URLs are kept as `/{slug}/`. A few former page URLs redirect:

- `/rates-2/` → `/trips/`
- `/capt-scott-wagner-bio/` → `/about/`
- `/fly-fishing-savannah-ga/` → `/fishing-savannah/`

## Contact

- Phone: 912-308-3700
- Email: Savannahfly@msn.com
- Half day: $400, 4 to 6 hours
- Full day: $500, 8+ hours

## Rebuild

Source markdown, inventory, and the newest trip photos were unpacked into `source/`. The generator is in `scripts/`.

```bash
python3 -m pip install pillow
python3 scripts/prepare_images.py
python3 scripts/build.py
python3 scripts/check_links.py
```

`prepare_images.py` optimizes the newest gallery photos and downloads any older report photos that the migrated posts use. It writes `assets/img/image-map.json`. `build.py` then writes the static HTML at the repo root.

To preview locally:

```bash
python3 -m http.server 8080
```

## Source notes

Content comes from the captured WordPress site: page copy, rates, bio, contact details, and 584 blog posts. Photos are Scott’s own trip pictures. No stock images were added.
