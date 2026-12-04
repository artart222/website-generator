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

## Payments

`integrations.payments` in `config.yaml` lists the providers. The demo
gateway (`commerce.payment.ir.shaparak_like`) only runs in development or
with `WG_ALLOW_MOCK_PAYMENTS=True`. Card-to-card (`commerce.payment.manual`)
shows your instructions on the order page and the seller confirms the
payment in the admin. Payment callbacks must be signed with
`WG_PAYMENT_CALLBACK_SECRET`.
