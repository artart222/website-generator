// Shop islands of wg-commerce: product gallery and variant panel, cart,
// checkout button and order status. wg-core's islands script (wg-islands.js)
// includes every enabled extension's islands/*.js inside
//   (function (wg) { ... })(window.wgIslands);
// and gives it the shared helpers below.
var t = wg.t;
var formatNumber = wg.formatNumber;
var formatMoney = wg.formatMoney;
var resolveUrl = wg.resolveUrl;
var getRuntimeConfig = wg.getRuntimeConfig;
var findRuntimeTarget = wg.findRuntimeTarget;
var WG_BASE_PATH = wg.basePath;

function setCheckoutFeedback(element, text, isError) {
  var feedback = element.querySelector('[data-checkout-feedback]');
  if (!feedback) {
    return;
  }
  feedback.textContent = text || '';
  feedback.style.color = isError ? '#8d1f1f' : '';
}

function readQuantity(element) {
  var selector = element.dataset.wgQuantitySelector;
  var input = selector ? document.querySelector(selector) : null;
  var value = input ? Number(input.value || 1) : 1;
  if (!Number.isFinite(value) || value < 1) {
    return 1;
  }
  return Math.round(value);
}

function readVariant(element) {
  var selector = element.dataset.wgVariantSelector;
  var input = selector ? document.querySelector(selector) : null;
  if (!input || !input.selectedOptions || !input.selectedOptions.length) {
    return null;
  }
  var option = input.selectedOptions[0];
  return {
    id: option.value || '',
    label: option.dataset.label || option.textContent || '',
    note: option.dataset.note || '',
    sku: option.dataset.sku || '',
    price: option.dataset.price || element.dataset.wgPrice || ''
  };
}

function readCart() {
  try {
    var raw = window.localStorage.getItem('wg-cart');
    if (!raw) {
      return { items: [] };
    }
    var parsed = JSON.parse(raw);
    if (!parsed || !Array.isArray(parsed.items)) {
      return { items: [] };
    }
    return parsed;
  } catch (error) {
    return { items: [] };
  }
}

function writeCart(cart) {
  try {
    window.localStorage.setItem('wg-cart', JSON.stringify(cart));
  } catch (error) {
    /* ignore localStorage failures */
  }
}

function renderCart(element) {
  var list = element.querySelector('[data-cart-list]');
  if (!list) {
    return;
  }
  var cart = readCart();
  list.innerHTML = '';
  if (!cart.items.length) {
    var emptyItem = document.createElement('li');
    emptyItem.className = 'wg-commerce-cart__item';
    emptyItem.textContent = t('cart_empty', 'Your cart is empty. Product selections will appear here.');
    list.appendChild(emptyItem);
    return;
  }
  cart.items.forEach(function (item) {
    var row = document.createElement('li');
    row.className = 'wg-commerce-cart__item';
    row.textContent = item.title + ' \u00d7' + formatNumber(item.quantity) + ' - ' + formatMoney(item.price, item.currency);
    list.appendChild(row);
  });
}

function syncCartFromSelection(element) {
  var variant = readVariant(element);
  var quantity = readQuantity(element);
  var cart = {
    items: [{
      sku: element.dataset.wgSku || '',
      title: element.dataset.wgProductTitle || t('product', 'Product'),
      price: variant && variant.price ? variant.price : element.dataset.wgPrice || '',
      currency: element.dataset.wgCurrency || 'IRR',
      quantity: quantity,
      variantId: variant ? variant.id : '',
      variantLabel: variant ? variant.label : ''
    }]
  };
  writeCart(cart);
  document.querySelectorAll('[data-wg-component="commerce/cart"]').forEach(renderCart);
}

function mountProductGallery() {
  document.querySelectorAll('[data-product-gallery]').forEach(function (gallery) {
    if (gallery.dataset.galleryMounted === 'true') {
      return;
    }
    var mainImage = gallery.querySelector('[data-product-main-image]');
    if (!mainImage) {
      gallery.dataset.galleryMounted = 'true';
      return;
    }
    gallery.querySelectorAll('[data-product-thumb]').forEach(function (thumb) {
      thumb.addEventListener('click', function () {
        if (mainImage.tagName === 'IMG') {
          mainImage.src = thumb.dataset.imageSrc || mainImage.src;
          mainImage.alt = thumb.dataset.imageAlt || mainImage.alt;
        }
        gallery.querySelectorAll('[data-product-thumb]').forEach(function (item) {
          item.classList.remove('is-active');
        });
        thumb.classList.add('is-active');
      });
    });
    gallery.dataset.galleryMounted = 'true';
  });
}

function mountProductPanel(element) {
  if (element.dataset.panelMounted === 'true') {
    return;
  }
  var selector = element.dataset.wgVariantSelector ? document.querySelector(element.dataset.wgVariantSelector) : null;
  var priceNode = document.querySelector('[data-product-price]');
  var noteNode = document.querySelector('[data-product-variant-note]');

  function syncVariant() {
    var variant = readVariant(element);
    if (variant && variant.price) {
      element.dataset.wgPrice = variant.price;
      if (priceNode) {
        priceNode.textContent = formatMoney(variant.price, priceNode.dataset.currency || element.dataset.wgCurrency);
      }
    } else if (priceNode) {
      priceNode.textContent = formatMoney(element.dataset.wgPrice || '', priceNode.dataset.currency || element.dataset.wgCurrency);
    }
    if (noteNode && variant) {
      noteNode.textContent = variant.note || '';
    }
  }

  if (selector) {
    selector.addEventListener('change', syncVariant);
  }
  syncVariant();
  element.dataset.panelMounted = 'true';
}

function mountCheckoutButton(element) {
  if (element.dataset.wgCheckoutMounted === 'true') {
    return;
  }
  var button = element.querySelector('button');
  if (!button) {
    return;
  }

  mountProductPanel(element);

  button.addEventListener('click', function () {
    button.disabled = true;
    setCheckoutFeedback(element, t('checkout_creating', 'Creating checkout session...'), false);
    syncCartFromSelection(element);

    var variant = readVariant(element);
    // Only WHAT and HOW MANY are sent; the runtime prices the order from
    // its own catalog and rejects client-supplied prices.
    var lineItem = {
      sku: (variant && variant.sku) || element.dataset.wgSku || '',
      quantity: readQuantity(element)
    };

    var payload = {
      success_url: resolveUrl(element.dataset.wgSuccessUrl || WG_BASE_PATH + '/order-confirmed/'),
      failure_url: resolveUrl(element.dataset.wgFailureUrl || WG_BASE_PATH + '/payment-not-completed/'),
      status_url: resolveUrl(element.dataset.wgStatusUrl || WG_BASE_PATH + '/order-status/'),
      lines: [lineItem]
    };

    getRuntimeConfig().then(function (runtimeConfig) {
      var target = findRuntimeTarget(runtimeConfig, element.dataset.wgRuntimeTarget || '');
      if (!target || !target.public_base_url) {
        throw new Error(t('runtime_not_configured', 'Runtime target is not configured'));
      }
      return fetch(target.public_base_url.replace(/\/$/, '') + '/checkout/session', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(payload)
      });
    }).then(function (response) {
      if (!response.ok) {
        throw new Error(t('checkout_request_failed', 'Checkout request failed'));
      }
      return response.json();
    }).then(function (payload) {
      if (payload && payload.order_id) {
        try {
          window.localStorage.setItem('wg-last-order-id', payload.order_id);
        } catch (error) {
          /* ignore localStorage failures */
        }
      }
      if (payload && payload.redirect_url) {
        window.location.href = payload.redirect_url;
        return;
      }
      throw new Error(t('checkout_missing_redirect', 'Checkout response missing redirect_url'));
    }).catch(function (error) {
      setCheckoutFeedback(element, error.message || t('checkout_failed', 'Checkout failed'), true);
      button.disabled = false;
    });
  });

  element.dataset.wgCheckoutMounted = 'true';
}

function renderOrderStatus(element, payload) {
  var result = element.querySelector('[data-order-status-result]');
  if (!result) {
    return;
  }
  if (!payload) {
    result.textContent = t('order_not_found', 'Order not found.');
    return;
  }
  var summary = payload.order_id + ' - ' + t('status_' + payload.status, payload.status);
  if (payload.variant_label) {
    summary += ' - ' + payload.variant_label;
  }
  if (payload.reference) {
    summary += ' - ' + t('reference', 'ref') + ' ' + payload.reference;
  }
  result.textContent = summary;
}

function mountOrderStatus(element) {
  if (element.dataset.statusMounted === 'true') {
    return;
  }
  var form = element.querySelector('[data-order-status-form]');
  var input = element.querySelector('[data-order-status-input]');
  if (!form || !input) {
    return;
  }

  function lookup(orderId) {
    if (!orderId) {
      renderOrderStatus(element, null);
      return Promise.resolve();
    }
    return getRuntimeConfig().then(function (runtimeConfig) {
      var target = findRuntimeTarget(runtimeConfig, element.dataset.wgRuntimeTarget || '');
      if (!target || !target.public_base_url) {
        throw new Error(t('runtime_not_configured', 'Runtime target is not configured'));
      }
      return fetch(target.public_base_url.replace(/\/$/, '') + '/orders/' + encodeURIComponent(orderId), {
        method: 'GET'
      });
    }).then(function (response) {
      if (!response.ok) {
        throw new Error(t('order_lookup_failed', 'Order status lookup failed'));
      }
      return response.json();
    }).then(function (payload) {
      renderOrderStatus(element, payload);
    }).catch(function (error) {
      var result = element.querySelector('[data-order-status-result]');
      if (result) {
        result.textContent = error.message || t('order_lookup_failed', 'Order status lookup failed');
      }
    });
  }

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    lookup(input.value.trim());
  });

  var params = new URLSearchParams(window.location.search);
  var presetOrderId = params.get('order_id') || '';
  if (!presetOrderId) {
    try {
      presetOrderId = window.localStorage.getItem('wg-last-order-id') || '';
    } catch (error) {
      presetOrderId = '';
    }
  }
  if (presetOrderId) {
    input.value = presetOrderId;
    lookup(presetOrderId);
  }

  element.dataset.statusMounted = 'true';
}

function mountCart(element) {
  if (element.dataset.cartMounted === 'true') {
    return;
  }
  renderCart(element);
  element.dataset.cartMounted = 'true';
}

wg.register('commerce/checkout_button', mountCheckoutButton);
wg.register('commerce/order_status', mountOrderStatus);
wg.register('commerce/cart', mountCart);
wg.onReady(mountProductGallery);
