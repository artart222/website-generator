# wg-studio

A self-hosted web panel for website-generator sites. One owner account signs
in with a browser (Persian by default, English one click away) and edits
pages and posts, builds the site and publishes it, without a terminal.

When `wg-runtime` (and `wg-commerce`) are installed, the same panel also
manages products, stock and orders, and the runtime serves it at `/studio/`.

```bash
pip install "website-generator[studio]"
wg studio create-owner owner     # asks for the password
wg studio                        # http://127.0.0.1:8790/studio/
```

See `docs/en/studio.md` (فارسی: `docs/fa/studio.md`).
