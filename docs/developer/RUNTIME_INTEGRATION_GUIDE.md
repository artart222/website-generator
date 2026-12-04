# Runtime Integration Guide

[فارسی](RUNTIME_INTEGRATION_GUIDE.fa.md)

This guide describes the supported runtime integration patterns for the website generator.

## Supported runtime target

The generator supports runtime targets of type `django_service`.

Example target:

```yaml
runtime:
  targets:
    - name: commerce-api
      type: django_service
      public_base_url: http://localhost:8787
```

## Catalog snapshot workflows

Use runtime catalog snapshots to fetch runtime data at build time.

```yaml
runtime:
  catalog_snapshot:
    enabled: true
    target: commerce-api
    url_path: /catalog/snapshot
    output_dir: ./output/data/runtime
```

When enabled, the build will request the runtime target and write the retrieved data into the configured `output_dir`.

## Runtime-backed collections

Runtime-backed collections can be configured to render product catalogs or other API-driven content.

Example:

```yaml
content:
  collections:
    shop:
      type: runtime_catalog
      model: product
      route:
        prefix: shop
      layout: product
```

The runtime target must expose the expected schema and item model for the build to generate pages correctly.

## Django runtime companion

The bundled Django runtime app lives in `wg_runtime/`.

To start it locally:

```bash
python wg_runtime/manage.py migrate
python wg_runtime/manage.py createsuperuser
python wg_runtime/manage.py bootstrap_runtime_roles
python wg_runtime/manage.py runserver 127.0.0.1:8787
```

The runtime admin UI is available at `http://127.0.0.1:8787/admin/`.

### Languages

The runtime is set up for Django's gettext: `LANGUAGES` is Persian and
English, `LocaleMiddleware` picks the language from `Accept-Language`, and
`RUNTIME_LANGUAGE_CODE` (default `en-us`) sets the default. Order, payment
and event status labels are marked with `gettext_lazy` and translated in
`wg_runtime/locale/fa/LC_MESSAGES/django.po`. After editing a `.po` file run
`python scripts/compile_messages.py` (no GNU gettext needed); CI-style
`--check` fails when a compiled `.mo` is stale. API field values such as
`status: "paid"` stay untranslated codes; the storefront translates them
with its `islands.status_*` strings.

## Runtime admin and order inspection

The runtime companion includes a Django admin interface for inspecting order, payment, and catalog state.

- Orders are read-only for audit purposes
- Inventory adjustments and product edits remain operational
- Runtime events can be replayed or requeued through admin tooling
- Sign-in is limited per account and per IP address (`WG_ADMIN_LOGIN_*`);
  `manage.py admin_unlock --user NAME` lifts a lockout (see
  [Admin sign-in limit](../en/commerce.md#admin-sign-in-limit))

## Adding a payment gateway

A gateway is one class implementing
`wg_contracts.integrations.PaymentProviderAdapter`; the core and the
runtime do not change. Register it from your package and list the package
in `WG_RUNTIME_ADAPTER_PROVIDERS`:

```python
class MyGateway:
    name = "mypsp.gateway"
    verifies_with_provider = True  # verify_callback asks the PSP itself

    def create_checkout_session(self, payload, provider_config): ...
    def verify_callback(self, payload, provider_config): ...
    def get_public_order_status(self, order_id, provider_config): ...
    def supports_currency(self, code): return code == "IRR"


class MyAdapters:
    def register_runtime_adapters(self, registry):
        registry.register(MyGateway.name, MyGateway, metadata={"kind": "payment_provider"})


def get_adapters():
    return MyAdapters()
```

```bash
WG_RUNTIME_ADAPTER_PROVIDERS=wg_commerce.extension:get_extension,mypsp.adapters:get_adapters
```

Then add a provider with `adapter: mypsp.gateway` under
`integrations.payments.providers`. The bundled
`commerce.payment.ir.shaparak_like` is a development mock (refused when
`DEBUG` is off); `commerce.payment.manual` is card-to-card, confirmed only
by the seller.

## Check your runtime integration

- Confirm `public_base_url` points to a running runtime service
- Verify the runtime target responds successfully to the configured snapshot URL
- Run `wg build` and confirm runtime data is present in `output/data/runtime`
- Confirm theme templates can consume the runtime-backed collection data
