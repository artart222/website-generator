"""The shop starters (``wg init --starter store`` / ``store-ir-payments``).

Registered in the ``wg.starters`` entry-point group, so they exist only when
``wg-commerce`` is installed. The blog, docs and portfolio starters stay in
``wg-core`` and have no shop or runtime settings.
"""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

from core.starters import common_files


def _store_base_files() -> dict[Path, str]:
    files = common_files(
        """
        version: 2
        site:
          name: Storefront
          description: Static-first commerce starter.
          base_url: http://localhost:8000
          navigation:
            - title: Home
              type: index
            - title: Shop
              collection_index: shop
            - title: Cart
              type: cart
            - title: Order Status
              type: order-status
        content:
          source_directory: ./source
          data_dir: ./source/data
          collections:
            shop:
              path: ./source/shop
              type: product
              model: product
              route:
                prefix: shop
              layout: document
              index:
                enabled: true
                layout: collection
                title: Shop
            pages:
              path: ./source/pages
              type: page
              model: page
              route:
                prefix: ""
              layout: document
        build:
          output_directory: ./output
          asset_dirs:
            - ./source/assets
          template_engine: django
          log_level: 20
        theme:
          name: minimal-blog
          settings: ./theme.settings.yaml
          site_theme_dir: ./site-theme
        extensions:
          enabled:
            - wg-commerce
            - wg-seo
            - wg-sitemap
            - CollectionIndexerPlugin
            - SpecialPagesPlugin
            - PageKeyWordExtractor
            - TaxonomyPlugin
            - FeedPlugin
        frontend:
          targets:
            - type: static_islands_bundle
              name: store-ui
              mount_base: /assets/frontend
          islands:
            - name: cart
              component: commerce/cart
            - name: checkout_button
              component: commerce/checkout_button
            - name: order_status
              component: commerce/order_status
        runtime:
          targets:
            - name: commerce-api
              type: django_service
              public_base_url: https://api.example.com
              capabilities:
                - checkout
                - payment_callback
                - order_status
          catalog_snapshot:
            enabled: false
            target: commerce-api
            url_path: /catalog/snapshot
            output_dir: ./output/data/runtime
        integrations:
          commerce:
            provider: wg-commerce
          payments:
            # Card-to-card: the shopper sees these details on the order status
            # page and enters nothing; you confirm the payment in the studio
            # (Orders) or the admin. Change them in the studio (Card-to-card)
            # or here. A real gateway is another provider whose adapter
            # implements PaymentProviderAdapter.
            default: card_to_card
            providers:
              card_to_card:
                adapter: commerce.payment.manual
                runtime_target: commerce-api
                currency: IRR
                card_number: 0000-0000-0000-0000
                account_holder: Your name
                bank_name: Your bank
                instructions: Transfer the total and write your order number in the transfer description.
              # Development only: a fake gateway to try checkout locally. The
              # runtime refuses it when DEBUG is off (unless
              # WG_ALLOW_MOCK_PAYMENTS=True for a demo).
              local_gateway:
                adapter: commerce.payment.ir.shaparak_like
                runtime_target: commerce-api
                currency: IRR
                callback_url: https://api.example.com/payments/callback
          notifications:
            default: local_console
            providers:
              local_console:
                adapter: commerce.notification.local_console
                destination: console
          shipping:
            default: flat_rate
            providers:
              flat_rate:
                adapter: commerce.shipping.flat_rate
                flat_rate: "0"
                currency: IRR
          accounting:
            default: local_export
            providers:
              local_export:
                # Written by the runtime to runtime-data/accounting/ next to
                # this file (or WG_RUNTIME_DATA_DIR), never into ./output:
                # everything in the build output is published.
                adapter: commerce.accounting.jsonl_exporter
          tax:
            default: simple_vat
            providers:
              simple_vat:
                adapter: commerce.tax.simple_vat
                rate_percent: "0"
                inclusive: false
        experimental:
          export_data:
            enabled: true
            output_dir: ./output/data
            include_collections: []
          react:
            enabled: false
            collection: ""
            app_dir: ./react-app
            export_subdir: ""
            base_path: ""
            asset_prefix: ""
          tailwind:
            enabled: false
            input: ./styles/tailwind.input.css
            output: ./styles/tailwind.css
            config: ./tailwind.config.js
            minify: false
        """
    )
    files[Path("source/pages/index.md")] = dedent(
        """\
        ---
        title: Home
        type: index
        layout: document
        blocks:
          - type: commerce/cart
        ---

        # Storefront

        Browse products and start checkout through runtime adapters.
        """
    )
    files[Path("source/pages/cart.md")] = dedent(
        """\
        ---
        title: Cart
        type: cart
        layout: document
        blocks:
          - type: commerce/cart
            settings:
              runtime_target: commerce-api
        ---
        """
    )
    files[Path("source/pages/order-status.md")] = dedent(
        """\
        ---
        title: Order Status
        type: order-status
        layout: document
        blocks:
          - type: commerce/order_status
            content:
              title: Check your order
              text: Runtime APIs can expose public order state here.
        ---

        # Order Status
        """
    )
    files[Path("source/shop/sample-product.md")] = dedent(
        """\
        ---
        title: Sample Product
        summary: Static product page with runtime checkout.
        sku: SKU-001
        price: 490000
        currency: IRR
        availability: in_stock
        payment_methods:
          - card_to_card
        type: product
        layout: document
        blocks:
          - type: commerce/checkout_button
            settings:
              runtime_target: commerce-api
        ---

        # Sample Product

        This page is static. Checkout is not.
        """
    )
    return files


def store_files() -> dict[Path, str]:
    return _store_base_files()


def store_ir_files() -> dict[Path, str]:
    files = _store_base_files()
    files[Path("config.yaml")] = files[Path("config.yaml")].replace(
        "local_gateway:",
        "iran_gateway:",
    )
    files[Path("config.yaml")] = files[Path("config.yaml")].replace(
        "rate_percent: \"0\"",
        "rate_percent: \"9\"",
    )
    return files
