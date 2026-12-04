# Studio (web panel)

[فارسی](../fa/studio.md)

The studio is a web panel for running a site from a browser: write posts
and pages, manage products and orders, change the theme, build, publish and
download a backup. It runs on your own computer or server (self-hosted), is
in Persian by default with an English switch, and has a single owner
account. Everything it does goes through the same code as the `wg` CLI, so
the command line keeps working next to it.

## Install

The studio is an optional package. It does not need the shop: a blog-only
install gets the panel without `wg-commerce`.

```bash
pip install "website-generator[studio]"
# shop + order runtime + studio
pip install "website-generator[all]"
```

From a checkout, `python scripts/install_editable.py` installs `wg-studio`
together with the other packages.

## Run it on your computer

```bash
cd my-site
wg studio create-owner owner   # asks for the password
wg studio                      # http://127.0.0.1:8790/studio/
```

`wg studio` creates the studio database (SQLite in `my-site/.wg-studio/`),
then serves the panel with Django's development server on `127.0.0.1`
only. `--site`, `--host` and `--port` change the folder and address;
`wg studio check` only creates the database and runs Django's checks.
Add `.wg-studio/` to your `.gitignore`.

When the order runtime (`website-generator[runtime]`) is installed, the
runtime serves the studio itself at `/studio/` and the shop sections
appear; Docker Compose needs no extra service.

## The owner account

The owner (an active user in the `studio_owner` group, or a superuser) can
do everything and adds the other users (see [Users and roles](#users-and-roles)).
An account without a studio role sees "This account cannot use the studio."
Create the owner with the CLI or, on
a server, with the management command:

```bash
export WG_STUDIO_OWNER_PASSWORD_FILE=/run/secrets/studio_owner_password
python -m wg_studio.manage create_studio_owner owner
```

The password comes from `WG_STUDIO_OWNER_PASSWORD` or
`WG_STUDIO_OWNER_PASSWORD_FILE`, or is asked for on the terminal. It is
never written to a file or the repository, and Django's password rules
apply. Every change in the panel is a POST form with a CSRF token; signing
out is a POST too.

**First-run setup.** Instead of creating the owner beforehand, a server can
let the owner choose their own password: set `WG_STUDIO_SETUP_CODE_FILE`
(or `WG_STUDIO_SETUP_CODE`) to a random one-time code. While no member of
`studio_owner` exists, the sign-in page links to `/studio/setup/`, which
asks for that code, a user name (`owner` by default; an existing account
name is refused) and the new password twice. The owner is created and
signed in, and the page closes for good. Wrong codes count as failed
sign-ins under the limit below. Docker Compose does this by default: see
[Docker Compose](docker.md#studio-in-compose).

## Sign-in limit

Failed sign-ins are counted per account and per IP address. After 5
failures for one account, or 20 from one address, within 15 minutes,
sign-in is refused for 15 minutes, even with the right password; the page
says "Too many failed sign-ins. Try again in N minutes." (in Persian on a
Persian panel) and answers HTTP 429. A successful sign-in clears the
count. The counts are in the database, so every worker shares them.

Every failure, lockout and refused attempt is logged (`wg_studio.security`)
and, with the shop runtime, written to its audit log with the account name
and address. Behind a reverse proxy set `WG_NUM_PROXIES` (Compose: `1`) so
the address is the client's, not the proxy's. To lift a lockout:

```bash
python -m wg_studio.manage studio_unlock --user owner   # or --ip 203.0.113.7, or --all
docker compose exec runtime python -m wg_runtime.container manage studio_unlock --user owner
```

Because an account lockout also stops the owner, keep the limits in the
Settings table below in line with how exposed your panel is.

## Users and roles

Three roles, each a Django group:

| Role | Group | May use |
| --- | --- | --- |
| Owner | `studio_owner` (or a superuser) | everything: shop setup, products, coupons, card-to-card, site and theme, publishing, backups, users and activity |
| Editor | `studio_editor` | pages and posts, images, the trash and **building**; not publishing (the owner publishes) |
| Order manager | `studio_orders` | the orders: viewing them, confirming card-to-card payments, sending, cancelling |

Each user sees only their sections; another page answers HTTP 403 with a
short explanation. **Users** (owner only) lists the accounts with their
role, last sign-in and status:

- **Invite someone** makes a one-time link for a role. It is shown once
  (only a hash is stored), works for 7 days and can be cancelled while it is
  open. The person opens it, chooses a user name and a password (Django's
  password rules) and is signed in with that role.
- **Change role** gives an account exactly one role; **Turn off** stops an
  account at once (it is signed out on its next request) and **Turn on**
  brings it back. Accounts are never deleted, so the activity log keeps
  their names.
- Nobody changes their own account here, and the last active owner cannot
  be demoted or turned off. A superuser is always an owner.

Every role signs in on the same page under the same [sign-in limit](#sign-in-limit);
wrong or used invite links count as failed sign-ins too.

**Activity** (owner only) shows the newest 200 studio events, filterable by
user: sign-ins (and failures and lockouts), page saves, uploads, trash,
products, coupons, payments settings, invites and role changes. It is
stored by the studio itself (`StudioAuditEvent`), so it works without the
shop; with the shop runtime installed the same events also go to its audit
log, as before.

With [several sites](deploy.md#several-sites-on-one-server) users and roles
are shared: an account works in every site with the same role. Builds and the
activity log are per site.

## Language and direction

The panel starts in Persian, right to left (`<html lang="fa" dir="rtl">`).
The language switch in the header changes it to English (left to right)
and remembers the choice in a cookie; the browser's language is ignored so
the default stays Persian. `WG_STUDIO_LANGUAGE=en` makes English the
default. All panel text is translated with gettext; the Persian catalog is
`packages/wg-studio/wg_studio/locale/fa/LC_MESSAGES/django.po`, and
`python scripts/studio_messages.py --check` fails when a string has no
translation.

## Pages and posts

**Pages and posts** lists the Markdown files of every collection in
`config.yaml` that has a `path` (a file belongs to the most specific
folder, so `source/blog/` posts are not listed again under `source/`).

- **New page or post** writes the same starting file as `wg new` (title,
  slug, type, layout, summary, date). The slug is made from the title
  (Persian slugs stay readable) and an existing file is never replaced.
- The editor has fields for the title, slug, summary, date and draft flag,
  a box for any other front matter as YAML (`tags`, `image`, ...) and the
  Markdown text. Saving keeps the order of the front matter keys and writes
  UTF-8 with LF line endings.
- **Preview** shows the text rendered with the build's Markdown settings in
  a sandboxed frame (no scripts run), without the theme and without saving.
- If the file changed on disk after you opened it (for example in a text
  editor or by `git pull`), saving stops and says so instead of
  overwriting it.
- Only `.md` files inside collection folders can be opened.
- **Move to trash** (at the bottom of the editor) asks first, then moves the
  file to the studio's trash; the next build no longer has the page. See
  [Trash](#trash) to put it back.

A front matter key the editor shows in its own field (title, slug, summary,
date, draft) cannot also be set in the YAML box. Saving edits the front
matter in place, like the settings files (see below): comments, key order,
quotes, blank lines and indentation stay, only changed keys are rewritten,
keys you removed are dropped and new keys are added at the end. A value you
change in the YAML box (for example a list of tags) is written again as a
whole, so comments inside that one value are not kept. If the front matter
cannot be edited in place, it is written fresh as before.

## Images

**Images** uploads pictures into the site's own files, so they are published
with the next build. The edit page of every page or post has an **Add an
image** box too: on a product page the picture is added to the front matter's
`images` list (the first one is the main picture), on any other page it is
added at the end of the text as a Markdown image with your description. On a shop product
(**Products**), the picture goes to the product's pictures, which the runtime
catalog hands to the build.

- Accepted: JPEG, PNG, GIF, WebP and AVIF, up to `WG_MEDIA_MAX_BYTES`
  (5 MB by default). The type is read from the file itself, not its name;
  SVG is refused because it can carry scripts, and a name that does not match
  the content (`photo.jpg` holding a PNG) is refused.
- Files are stored in the first `build.asset_dirs` folder under `uploads/`
  (`source/assets/uploads/`), served at `/assets/uploads/`. The name is
  lowercase Latin letters, digits and dashes from the original name plus part
  of the content hash (`tea-tray-1a2b3c4d5e.png`), so a file is never
  overwritten by a different one. When `build.asset_dirs` is empty, or points
  outside the site, the studio refuses uploads because nothing would be
  published.
- Removing a picture from a product keeps the file. Delete unused files from
  the `uploads` folder by hand.
- Uploads made in the runtime's Django admin (`MediaAsset`) follow the same
  rules.

## Site and theme

**Site and theme** changes three files:

- `config.yaml`: only `site.name`, `site.language` (fa or en),
  `site.direction`, `site.currency_display` (rial is the Persian default;
  Toman is an explicit choice) and `theme.name` (one of the installed or
  project themes). Other keys are left as they are.
- `theme.settings.yaml`: the preset and the design tokens the theme
  declares in its `theme.yaml` (colors get a color picker). Only values
  that differ from the theme's default are written. A token must be one
  plain CSS value: `;`, `{`, `}`, `<`, `>`, `\` and comments are refused.
- `site-theme/`: the list of your override files, and **Copy** to copy one
  theme file there (the same as `wg theme eject`). Edit the copy with a text
  editor; the studio never overwrites an existing override. **Remove**
  moves an override to the trash (after asking), so the theme's own file is
  used again at the next build.

Saving changes only the values above and keeps the rest of the file as you
wrote it: comments, key order, blank lines, quotes and indentation stay
(the studio edits YAML with ruamel.yaml in round-trip mode). A new key is
added at the end of its section; `auto` values that are not in the file
yet are not added. Block lists are written in the style of the first list
in the file. If the file cannot be read as a YAML mapping, nothing is
saved. Before each save the previous file is still copied to
`<data dir>/backups/` (`.wg-studio/backups/` by default). Build the site
to apply the changes.

## Trash

Deleting a page, a post or a theme override never removes the file at once.
The studio asks first (a separate page with a POST button), then moves the
file to `<data dir>/trash/<id>/` (`.wg-studio/trash/` by default) with a
small `item.json` that records where it was, when and by whom. The trash is
outside the site folder, so builds and `wg` commands do not see it.

- **Trash** lists the deleted files, newest first.
- **Put back** copies a file to where it was. If a new file with the same
  name is there now, nothing is overwritten; rename or delete that file
  first.
- **Delete for good** asks again, then removes the item from the trash.

With the order runtime installed, each of these steps is also written to the
audit log. Backups (see below) do not include the trash.

## Build

**Build and publish → Build now** builds the whole site, the same as
`wg build`: the studio starts `python -m wg_studio.worker build` in the
site folder, which runs the normal build pipeline. The request returns at
once; the run page shows the log as it grows (it refreshes itself) and ends
with **Succeeded** or **Failed**. A failed run keeps the error and the
traceback at the end of the log.

```bash
# the same build by hand, from the site folder
python -m wg_studio.worker build --config config.yaml
```

Only one build or publish runs at a time. Runs are kept in the studio
database (the last 200 KB of each log); a run that never finished, for
example because the server restarted, is marked failed after an hour. The
worker is a separate process, so a crash in a build never takes the panel
down; no Celery or Redis is needed.

## Publish

**Publish now** builds the site again and sends it to a target with the
same deploy adapters as `wg deploy` (`same_server`, `github_pages`,
`cloudflare_pages`, `git_push`). Targets come from `deploy.targets` in
`config.yaml`; tokens and passwords are read from the server's environment
(`token_env: ...`), never typed into the panel or stored in the database,
and a target that holds a secret in `config.yaml` is refused. The run page
shows the log and, when done, the site address.

When `WG_STUDIO_PUBLISH_DIR` is set, a **this_server** target publishes
into that folder (a `same_server` target that is not written to
`config.yaml`). Docker Compose sets it to the
folder nginx serves; see [Docker Compose](docker.md).

## Products and stock

With the order runtime installed, **Products** manages the shop database
(the same products the runtime's Django admin edits):

- A product has a name, a slug (made from the name when empty; Latin
  letters, digits and dashes), a description and a published switch.
- Each product needs at least one variant: a name, an SKU, a price and a
  currency. Prices are stored in the currency's unit (`IRR` = rial) and
  shown in rial; Toman appears only when the site sets
  `site.currency_display: toman`. New variants on a Persian site default to
  `IRR`.
- **Stock** sets the number available to sell and the number reserved for
  open orders. Checkout reserves stock by itself and the order's status
  releases or uses it (see [Cart and stock](commerce.md#cart-and-stock));
  the reserved number here is for corrections. Every change is recorded in the stock history (and the audit
  log) with who changed it, both numbers before and after, and why, as the
  admin does. If an order or another tab changed either number after you
  opened the page, the studio asks you to check the new numbers instead of
  overwriting them.
- The reserved number cannot go below zero. The page shows how many units
  open orders need (orders waiting for payment, whose payment failed, or paid and
  not sent yet).
  Saving a reserved number below that is refused unless you tick **Save
  even though open orders need more than this**; the stock history marks
  such a change as "below open orders". The row is locked while it is
  saved, so two saves cannot mix.
- **Delete or archive** (at the bottom of a product or variant page) asks
  first and says what will happen. A product or variant that no order uses
  is deleted with its stock record. One that an order line points to, or
  that has reserved stock, is **archived** instead: it is unpublished (so
  it is not listed and checkout refuses it), marked archived, and every
  order keeps its link to it. Archived products are listed under
  **Archived products**; **Take out of the archive** brings one back as
  hidden, and you publish it when you are ready. An archived item cannot be
  published without taking it out of the archive first.
- Deleting and archiving are written to the audit log with a copy of the
  product's name, SKUs, prices and stock. Build the site afterwards so the
  shop pages show the change.

## Orders

**Orders** lists the shop's orders (newest first, filter by status) with
totals in rial and dates in the panel's time zone (`WG_STUDIO_TIME_ZONE`,
Jalali in the Persian panel). An order page shows the items, totals,
payment details, what the customer entered at checkout and the status
history. The studio never edits an order's status directly; it offers only
the moves the order's state machine allows, each as a POST button:

- **Payment received**: for a card-to-card order waiting for payment. Check
  your bank account first; you can add the transfer reference and a note.
  This is the only way such an order becomes paid: the customer's browser,
  a link or a payment callback cannot do it.
- **Mark as sent**: a paid order becomes fulfilled.
- **Cancel this unpaid order**: only for orders that are not paid. Unpaid
  orders are never cancelled automatically.

Each move is recorded in the order history and the audit log with your
user name, exactly as when it is done from the Django admin.

Orders cannot be deleted from the studio. An order is the record of what a
customer bought and paid (for card-to-card orders, the only record of the
transfer you confirmed), and it is what refunds, tax reports and the audit
log refer to. An order you do not want to keep working on is cancelled
(while unpaid) or refunded through the state machine, and it stays in the
list with that status.

## Coupons

**Coupons** lists every code with its discount, minimum order, uses, last
day and status (active, not started yet, expired, used up or off). A coupon
has a **code** (Latin letters, digits, `-` and `_`; stored upper-case), a
**discount type** (percent off the items or a fixed amount), the
**discount**, its **currency** (IRR by default on a Persian site; amounts
are in rial), a **minimum order** (the items' subtotal before tax and
shipping), an optional **maximum number of orders**, and **valid from** /
**valid until (inclusive)** dates. Dates are whole days in the studio's time
zone (`WG_STUDIO_TIME_ZONE`, Asia/Tehran by default) and can be written in
the Jalali calendar (`1405-01-01`, Persian digits are fine) or the
Gregorian one (`2026-03-21`); the Persian panel shows them in Jalali.

A saved coupon works at checkout right away; no build is needed. Coupons
are never deleted, so orders keep pointing at theirs: **Turn off** stops a
coupon (and **Turn on** brings it back). The coupon page lists the recent
orders that used it, and an order's page shows its coupon and discount.
Every change is in the audit log.

## Card-to-card

**Card-to-card** sets what the customer sees on the order status page after
ordering: the card number (16 digits; Persian digits and spaces are fine,
it is saved as `6037-9911-2222-3333`), the account holder, the bank and a
short note. **Use card-to-card for new orders** makes it the default
payment method. The details are saved in `config.yaml`
(`integrations.payments.providers.card_to_card`, comments kept, a backup
first) and the runtime uses them for the next order without a restart. A
card number is public; never put passwords or gateway keys there. The
customer enters nothing; you confirm the payment on the order page
(**Payment received**).

## Backup and restore

**Backup → Download a backup** gives one zip file:

- `site/`: the site folder without the build output, `.git`, virtual
  environments, `node_modules`, caches, `.env` files, `*.sqlite3`, key
  files, folders named `secrets` and the studio data folder.
- `database.json`: the database (accounts, products, stock, orders, audit
  log, studio runs) as Django `dumpdata`.
- `manifest.json` (when and what) and `RESTORE.txt` (these steps).

The zip holds customer details and password hashes; keep it like a
password. Secrets (Django key, payment secrets, deploy tokens) are not in
it: they live in the environment or the secrets volume.

To restore on a new computer or server:

```bash
unzip my-site-backup-20261204-1200.zip -d restore
cp -r restore/site ./my-site
export WG_STUDIO_SITE_DIR="$PWD/my-site"
python -m wg_studio.manage migrate          # an empty database
python -m wg_studio.manage loaddata restore/database.json
wg studio                                   # then build and publish
```

With the runtime (or Docker Compose) use its database and management
command instead: `docker compose exec runtime python -m wg_runtime.container
manage loaddata /path/in/container/database.json`. Load into an empty
database only (fresh install, after `migrate`): loading over existing data
can clash on unique fields. On Windows, unzip with Explorer and use
`set`/`$env:` instead of `export`.

## Settings

All settings are environment variables; secrets are never stored in files.

| Variable | Default | Meaning |
|---|---|---|
| `WG_STUDIO_SITE_DIR` | folder of `WG_CONFIG_PATH`, else the current folder | The site the studio edits. |
| `WG_STUDIO_CONFIG` | `config.yaml` in the site folder | The site configuration file. |
| `WG_STUDIO_DATA_DIR` | `<site>/.wg-studio` | Studio database and build logs. |
| `WG_STUDIO_DATABASE_URL` | SQLite in the data folder | Standalone studio database (the runtime uses its own). |
| `WG_STUDIO_LANGUAGE` | `fa` | Default panel language. |
| `WG_STUDIO_TIME_ZONE` | `Asia/Tehran` | Time zone for dates in the panel. |
| `WG_STUDIO_ENABLED` | `True` | Set `False` to keep the runtime from mounting `/studio/`. |
| `WG_STUDIO_SETUP_CODE` / `WG_STUDIO_SETUP_CODE_FILE` | (empty) | One-time code for the first-run setup page; see [The owner account](#the-owner-account). |
| `WG_STUDIO_LOGIN_MAX_FAILURES` | `5` | Failed sign-ins per account before a lockout (`0`: no limit). |
| `WG_STUDIO_LOGIN_IP_MAX_FAILURES` | `20` | Failed sign-ins per IP address before a lockout (`0`: no limit). |
| `WG_MEDIA_MAX_BYTES` | `5242880` | Largest image upload in bytes; see [Images](#images). |
| `WG_STUDIO_LOGIN_WINDOW` | `900` | Seconds the failures are counted over. |
| `WG_STUDIO_LOGIN_LOCKOUT` | `900` | Seconds a lockout lasts. |
| `DJANGO_SECRET_KEY` / `DJANGO_SECRET_KEY_FILE` | none | Required outside `DJANGO_DEBUG=True`. |
