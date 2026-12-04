# Shop and runtime

[فارسی](../fa/commerce.md)

## How the pieces fit

The shop pages are static: products are Markdown files (or a snapshot from
the runtime) and the cart, checkout button and order status are small
scripts on the page. Checkout talks to the runtime, a Django service with
the order database, payment gateways and the admin panel. The static site
and the runtime can live on different hosts.

## A product page

```yaml
---
title: Copper Tea Tray
sku: COPPER-TRAY-01
price: 3290000
currency: IRR
availability: in_stock
---
```

Prices are in rial and shown with Persian digits on Persian sites.

## Prices and dates

Amounts are stored in the currency's unit (`IRR` = rial). On a Persian site
every shop screen shows them in **rial** with Persian digits
(`۳٬۲۹۰٬۰۰۰ ریال`) and dates in the **Jalali** calendar
(`۱ فروردین ۱۴۰۵، ۱۲:۰۰`): product pages and listings, the cart, the order
status page (in the visitor's time zone), the studio and the order
e-mails. **Toman is opt-in only**: set `site.currency_display: toman` to
show `IRR` amounts divided by 10 with the label `تومان`. `site.digits`,
`site.calendar` and `site.locale` override the rest (all `auto` by
default). The formatting code is shared (`wg_contracts.l10n`, re-exported
by `core.l10n`), so the static pages, the islands script, the studio and the
runtime show the same text.

## Cart and stock

**Add to cart** on a product page puts the product (and the chosen variant)
in a cart kept in the browser; adding the same product again raises its
quantity. The `commerce/cart` block (the store starters have a `/cart/`
page) lists the items with a quantity field and **Remove**, an estimated
total and a **Checkout** button that sends every line at once. **Buy now**
still checks out a single product and leaves the cart as it is.

The browser sends only SKUs and quantities. The runtime prices every line
from its own catalog (a price sent by the browser is refused), merges
repeated SKUs and, in one database transaction with the stock rows locked
(`select_for_update`), moves the ordered quantity from *available* to
*reserved*. If any line has too little stock the whole order is refused
(HTTP 409, `code: out_of_stock`, with what is left) and nothing is written.

The reservation follows the order:

- cancelled (only the seller cancels; unpaid orders are **never** cancelled
  automatically): the units go back to available stock;
- refunded before it was sent: the units go back to available stock;
- sent (fulfilled): the units leave the reserved count;
- a failed payment keeps the reservation, so the shopper can pay again.

Every change is written to the stock history with the order number.
Variants that have no stock record are not stock-tracked and are never
limited.

## Coupons

The cart has a **Coupon code** field. **Apply** asks the runtime what the
cart would pay (`POST /coupons/check` with the code and the SKUs and
quantities; nothing is reserved or counted), and **Checkout** sends the code
with the order (`"coupon": "NOWRUZ"`). The browser never sends an amount: a
`discount`, `discount_amount` or any other price field is refused, and the
runtime works out the discount from its own subtotal:

- **percent** (`value` 1 to 100) or **fixed amount** (`value` in the
  coupon's currency: rial for `IRR`);
- the discount is taken off the items' subtotal **before** tax and
  shipping, is never more than the subtotal and is rounded down to a whole
  rial (to a cent in other currencies);
- a coupon works only for orders in its own currency, from `starts_at`
  until `expires_at`, at or above `min_order_amount`, and for at most
  `max_uses` orders. The use is counted inside the checkout transaction with
  one conditional update, so two shoppers cannot both take the last use;
  cancelling an order gives its use back (once).

A refused code gives HTTP 400 with `code: invalid_coupon` and a `reason`:
`not_found`, `inactive`, `not_started`, `expired`, `used_up`,
`below_minimum` (with `minimum` and `currency`) or `currency_mismatch`; no
order is created and no stock is reserved. The cart shows each reason in
Persian or English. Codes are case-insensitive and Persian digits are
accepted (`nowruz۱۴۰۵` is `NOWRUZ1405`).

The order keeps `coupon_code` and `discount_amount` (also in
`metadata.coupon`); the order status page and API, the order e-mails, the
studio and the accounting export show them, and the payment and accounting
events carry `subtotal_amount`, `discount_amount`, `coupon_code`,
`tax_amount`, `shipping_amount` and `total_amount`. Coupons are managed in
the studio (**Coupons**) or the Django admin. The dev mock runtime has no
coupons and refuses a code instead of ignoring it.

## Accounting export

The `commerce.accounting.jsonl_exporter` adapter appends one JSON line per
order event (created, paid, refunded) for your bookkeeping. These are
financial records, so they never go into the build output, which is
published as-is:

- by default the file is `runtime-data/accounting/accounting-export.jsonl`
  next to `config.yaml`; `WG_RUNTIME_DATA_DIR` moves the folder (Compose
  uses the `runtime-data` volume) and `WG_ACCOUNTING_EXPORT_FILE` names the
  file directly;
- an `output_file` inside `build.output_directory` (or the studio's publish
  folder) is refused: `wg build` stops with a configuration error and the
  runtime does not write it (the event is not retried);
- `runtime-data/` is in `.gitignore`.
- with [several sites](deploy.md#several-sites-on-one-server) each site has
  its own file (`orders.<key>.jsonl`, or under `sites/<key>/`).

## Order e-mails

The runtime can e-mail the shopper and you when an order is placed, paid
and sent. It is off until you turn it on; everything is set in the
runtime's environment (`.env` with Compose), never in `config.yaml`:

```bash
WG_EMAIL_NOTIFICATIONS=True
WG_EMAIL_SELLER=you@example.com          # comma-separated, may be empty
WG_EMAIL_FROM="Bazaar Atelier <shop@example.com>"
WG_SMTP_HOST=smtp.example.com
WG_SMTP_PORT=587                         # WG_SMTP_SSL=True for port 465
WG_SMTP_USER=shop@example.com
WG_SMTP_PASSWORD_FILE=/run/secrets/smtp # or WG_SMTP_PASSWORD; Compose: docker.md
```

These environment variables are unchanged. The runtime maps them to Django's
`MAILERS` setting (Django 6.1).


- The cart has an optional e-mail field; without it only you are mailed.
- Order placed: the order lines and total; with card-to-card the shopper
  also gets the amount, your card details and the status link, and you are
  reminded to confirm the payment in the studio.
- Paid (after you confirm) and sent (fulfilled): one e-mail each.
- The text is Persian or English after `site.language`
  (`WG_EMAIL_LANGUAGE` overrides it), amounts in rial (Toman only when the
  site opts in), Persian dates in Jalali, times in `WG_EMAIL_TIME_ZONE`
  (default `Asia/Tehran`).
- Each e-mail is an outbox event, sent once per order and kind. Celery
  sends it when a worker runs; when the broker cannot be reached, or with
  `WG_EMAIL_SYNC=True`, it is sent right after the request. An SMTP error
  never fails the checkout; the event is retried with back-off.

## Commerce is optional

`wg-core` knows nothing about prices, carts or payments. Everything shop
related comes from the `wg-commerce` extension, enabled with `wg-commerce`
in `extensions.enabled`. Without it a blog, docs or portfolio site builds
the same as before. With it enabled:

- product pages get `page_price`, `page_compare_price`,
  `page_price_display`, `page_compare_price_display`, `page_currency` and
  `page_availability_label` (from the product's front matter or model);
- collection, tag and category listings show the price, the stock label
  and a "Buy now" link on product cards;
- a `runtime_catalog` collection (products from the runtime's catalog
  snapshot) is turned into product pages. Without `wg-commerce` such a
  collection stays empty and the build logs a warning;
- the `product` layout and the cart, checkout and order-status scripts come
  with the extension, so every theme can show product pages (a theme may
  bring its own `layouts/product.html`). Without `wg-commerce`, product pages
  use the theme's `document` layout;
- `wg init my-shop --starter store` (or `store-ir-payments`) creates a shop
  site. These starters come with `wg-commerce`; the blog, docs and portfolio
  starters have no shop, runtime or payment settings.

Install the shop with `pip install "website-generator[commerce]"` (and the
runtime with `[runtime]`); the plain `pip install website-generator` has
neither.

## Run the runtime locally

```bash
wg runtime django
```

Or with the admin set up by hand:

```bash
cd packages/wg-runtime
python wg_runtime/manage.py migrate
python wg_runtime/manage.py createsuperuser
python wg_runtime/manage.py bootstrap_runtime_roles
python wg_runtime/manage.py runserver 127.0.0.1:8787
```

The admin panel is at http://127.0.0.1:8787/admin/. For production use
[Docker Compose](docker.md), which adds PostgreSQL, gunicorn and nginx.

### Admin sign-in limit

`/admin/` counts failed sign-ins per account and per IP address, the same
way the studio does. After 5 failures for one account, or 20 from one
address, within 15 minutes, sign-in is refused (HTTP 429, "Too many failed
sign-ins") for 15 minutes, even with the right password. A successful
sign-in clears the count. Failures, lockouts and refused attempts are
written to the audit log (**Audit events** in the admin) and the
`wg_runtime.security` logger.

| Variable | Default | Meaning |
|---|---|---|
| `WG_ADMIN_LOGIN_MAX_FAILURES` | `5` | Failed sign-ins per account before a lockout (`0`: no limit) |
| `WG_ADMIN_LOGIN_IP_MAX_FAILURES` | `20` | Failed sign-ins per IP address before a lockout (`0`: no limit) |
| `WG_ADMIN_LOGIN_WINDOW` | `900` | Seconds the failures are counted over |
| `WG_ADMIN_LOGIN_LOCKOUT` | `900` | Seconds sign-in stays locked |

An unset `WG_ADMIN_LOGIN_*` variable uses the studio's `WG_STUDIO_LOGIN_*`
value, so one set of settings covers both panels. Behind a proxy set
`WG_NUM_PROXIES` (Compose sets `1` for its nginx) so the client's address
is counted, not the proxy's. To lift a lockout:

```bash
python wg_runtime/manage.py admin_unlock --user admin   # or --ip 203.0.113.7, or --all
docker compose exec runtime python -m wg_runtime.container manage admin_unlock --user admin
```

## Payments

`integrations.payments` in `config.yaml` lists the providers; `default` is
the one new orders use. The demo site in this repository, and the store starters, use card-to-card.

**Card-to-card** (`commerce.payment.manual`):

1. Checkout creates the order as *waiting for payment* (the stock is
   reserved) and sends the shopper to the order status page.
2. That page shows the amount, your card number, account holder, bank and
   note, and asks the shopper to write the order number in the transfer
   description. The shopper enters nothing: no receipt upload, no form.
3. When the money is in your account, open the order in the studio
   (**Orders**) or the admin and press **Payment received**. Only the
   seller can do this; a link, the shopper's browser or a payment callback
   cannot mark the order paid. Unpaid orders are never cancelled
   automatically.

Set the card details in the studio (**Card-to-card**) or by hand:

```yaml
integrations:
  payments:
    default: card_to_card
    providers:
      card_to_card:
        adapter: commerce.payment.manual
        card_number: 6037-0000-0000-0000
        account_holder: Your name
        bank_name: Your bank
        instructions: Write your order number in the transfer description.
```

The runtime notices when `config.yaml` changes, so new orders show the new
details without a restart; existing orders keep the details they were
given. The public order status (`GET /orders/<id>`) returns the lines, the
totals and these payment details, but not what the customer entered at
checkout.

**The bundled mock gateway** (`commerce.payment.ir.shaparak_like`) is for
development only: the runtime refuses it when `DEBUG` is off unless
`WG_ALLOW_MOCK_PAYMENTS=True` is set to try it. The demo site does not use
it. Never use it for real orders. Payment callbacks must be signed with `WG_PAYMENT_CALLBACK_SECRET`.

**Adding a real gateway** needs no change to the core or the runtime:
write a class that implements
`wg_contracts.integrations.PaymentProviderAdapter`
(`create_checkout_session`, `verify_callback`, `get_public_order_status`,
`supports_currency`), register it from your package's
`register_runtime_adapters(registry)` with `kind: payment_provider`, add
the package to `WG_RUNTIME_ADAPTER_PROVIDERS` (comma-separated,
`module:callable`, default `wg_commerce.extension:get_extension`) and name
its adapter in `integrations.payments.providers`. The runtime always
passes the amount it computed itself, and an order only becomes paid when
`verify_callback` confirms the payment and the amount.
