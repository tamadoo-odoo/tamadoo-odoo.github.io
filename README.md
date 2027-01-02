# Tamadoo Odoo Apps site

Static marketing site for the Tamadoo modules on the Odoo Apps Store. Every page is generated
from the `tamadoo_store` repository and written to `docs/`, which GitHub Pages serves as is.

## Rebuild

```bash
python3 generator/build.py --site-url https://tamadoo-odoo.github.io/
python3 generator/check_site.py
```

- `--site-url` is the public base URL (default `https://tamadoo-odoo.github.io/`). It is used only for
  canonical URLs, Open Graph images, JSON-LD, `sitemap.xml`, `robots.txt` and `404.html`; all other
  links are relative, so a sub-path such as `https://user.github.io/tamadoo/` works too.
- `--store PATH` points at the `tamadoo_store` repository (default `../tamadoo_store`). Branches
  `20.0` .. `16.0` are read with `git show`; nothing is checked out. Text and screenshots come
  from `20.0`, or the newest series that has the module.
- `--status PATH` is the store audit result (default `../tasks/store_audit/store_status.json`). A series
  that is not live on apps.odoo.com gets no store button, only a "not listed yet" note. `--no-status`
  links every series.
- Run it with a Python that has Pillow (e.g. a workspace Odoo venv) to convert screenshots to WebP and
  to draw the module pictures. Plain `python3` without Pillow copies the original PNG files (larger site)
  and falls back to the store banners. Converted images are cached in `generator/.cache/` (not committed).
- Module pictures: the site does not show the store `banner.png` (its version text is per series).
  `generator/share.py` draws `assets/<module>/share.jpg` (1200x630: wordmark, title, summary, "Odoo 16–20",
  "Free", category, one listing screenshot) and `card.jpg` (600x315, same picture) for every module, and the
  neutral `assets/tamadoo/share.jpg` for the home, category and collection pages. `share.jpg` is the
  `og:image`, `twitter:image`, JSON-LD image and the picture on the module page; `card.jpg` is used in lists.
  The screenshot is the first one of the listing that is not a settings screen; `SHARE_SHOT` at the top of
  `generator/build.py` names another one per module. Fonts: `generator/brand/fonts` (Lato, OFL).
  The same input gives the same file, so a rebuild changes only pictures whose text or screenshot changed.
- YouTube videos: add `"tamadoo_<module>": "<youtube id>"` to `generator/videos.json` (or a
  `youtube_id` key in the manifest) and rebuild.
- Own demo videos: put `<module>.mp4` (H.264, faststart) and a `<module>.jpg` poster in `generator/videos/`
  and add `"tamadoo_<module>": {"file": "<module>.mp4", "poster": "<module>.jpg", "seconds": 42.7,
  "date": "YYYY-MM-DD"}` to `generator/videos.json`. The build copies `generator/videos/` to `docs/videos/`
  and shows a `<video>` player near the top of the module page.
- Collection pages `free/`, `videos/`, `indonesia/` and `designs/` are built from `COLLECTIONS` (and the `INDONESIA` list) at the
  top of `generator/build.py`; free apps and apps with a video are picked up automatically.
- `indonesia/documents/` presents the Indonesian paperwork modules as one set (`DOC_SET` at the top of
  `generator/build.py`: the texts, the modules of each part and one listing screenshot per part). A part is
  shown only while its first module has a store listing. The page is linked from the menu, the home page,
  `indonesia/`, `designs/` and a "Used together" section on the page of each module of the set.
- The order of the families on `designs/` is `DESIGN_ORDER`.
- Add-on packs have a page of their own but no card in the home and category lists: the card of their module
  says "+ N add-on packs" and is found by a search for a pack's name.
- Version wording: listing text comes from the newest series, so it says "Odoo 20". Where every other series
  of the module has the same sentence with its own number, the page says "Odoo 16–20" (the versions of the
  module). Headings, links, lines ending with a colon and sentences that differ between series stay as written.
- Add-on packs: a module named `<something>_pack_<N>` whose manifest `depends` on another module of the
  store repository is shown as a pack of that module. Its page links to the base module, the base module page
  lists its packs, and `designs/` groups every module that has packs with those packs. Nothing is listed by hand.
- Featured apps and category mapping are at the top of `generator/build.py`; styles are in
  `generator/site.css` (copied to `docs/assets/site.css`).

`check_site.py` checks every internal link and image, the share picture of every page, tag balance, alt text, unique titles and
descriptions, words listed one per line in the untracked file `generator/.banned_words`, and prints the page count and total size. It exits non-zero on any problem.

## Publish on GitHub Pages

1. Create a public repository (for the root domain: `tamadoo-odoo.github.io` under the
   `tamadoo-odoo` organization) and push this repository's `main` branch to it.
2. Settings > Pages > Build and deployment: Source "Deploy from a branch", branch `main`, folder `/docs`.
3. After the first deploy, submit `<site-url>/sitemap.xml` in Google Search Console.

After any listing change in `tamadoo_store` (names, summaries, pictures, new series), run the two
commands above, commit `docs/` and push.
