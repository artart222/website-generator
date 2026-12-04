// Shop islands of wg-commerce: product gallery and variant panel, cart,
// checkout button and order status. wg-core's islands script (wg-islands.js)
// includes every enabled extension's islands/*.js inside
//   (function (wg) { ... })(window.wgIslands);
// and gives it the shared helpers below.
var t = wg.t;
var formatNumber = wg.formatNumber;
var formatMoney = wg.formatMoney;
var formatDate = wg.formatDate;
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

function cartLines(cart) {
  return cart.items.map(function (item) {
    return { sku: item.sku, quantity: item.quantity };
  });
}

function refreshCarts() {
  document.querySelectorAll('[data-wg-component="commerce/cart"]').forEach(renderCart);
}

function setCartQuantity(sku, quantity) {
  var cart = readCart();
  cart.items = cart.items.filter(function (item) {
    if (item.sku === sku) {
      item.quantity = quantity;
    }
    return item.quantity > 0;
  });
  writeCart(cart);
  refreshCarts();
}

function renderCart(element) {
  var list = element.querySelector('[data-cart-list]');
  if (!list) {
    return;
  }
  var cart = readCart();
  var totalNode = element.querySelector('[data-cart-total]');
  var checkout = element.querySelector('[data-cart-checkout]');
  list.innerHTML = '';
  if (checkout) {
    checkout.disabled = !cart.items.length;
  }
  if (!cart.items.length) {
    var emptyItem = document.createElement('li');
    emptyItem.className = 'wg-commerce-cart__item wg-commerce-cart__item--empty';
    emptyItem.textContent = t('cart_empty', 'Your cart is empty. Product selections will appear here.');
    list.appendChild(emptyItem);
    if (totalNode) {
      totalNode.textContent = '';
    }
    return;
  }
  var total = 0;
  var currency = '';
  cart.items.forEach(function (item) {
    var row = document.createElement('li');
    row.className = 'wg-commerce-cart__item';
    var name = document.createElement('span');
    name.className = 'wg-commerce-cart__name';
    name.textContent = item.title + (item.variantLabel ? ' - ' + item.variantLabel : '');
    var quantity = document.createElement('input');
    quantity.type = 'number';
    quantity.min = '1';
    quantity.step = '1';
    quantity.value = String(item.quantity);
    quantity.className = 'wg-commerce-cart__quantity';
    quantity.setAttribute('aria-label', t('cart_quantity', 'Quantity') + ': ' + item.title);
    quantity.addEventListener('change', function () {
      var value = Math.round(Number(quantity.value));
      setCartQuantity(item.sku, Number.isFinite(value) && value > 0 ? value : 1);
    });
    var price = document.createElement('span');
    price.className = 'wg-commerce-cart__price';
    price.textContent = formatMoney(Number(item.price || 0) * item.quantity, item.currency);
    var remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'wg-commerce-cart__remove';
    remove.textContent = t('cart_remove', 'Remove');
    // Name the product for screen readers: every row has a "Remove" button.
    remove.setAttribute('aria-label', t('cart_remove', 'Remove') + ': ' + item.title);
    remove.addEventListener('click', function () {
      setCartQuantity(item.sku, 0);
      // The row is gone: keep keyboard focus in the cart instead of losing it.
      if (typeof list.focus === 'function') {
        list.focus();
      }
    });
    row.appendChild(name);
    row.appendChild(quantity);
    row.appendChild(price);
    row.appendChild(remove);
    list.appendChild(row);
    total += Number(item.price || 0) * item.quantity;
    currency = currency || item.currency;
  });
  if (totalNode) {
    totalNode.textContent = t('cart_total', 'Total') + ': ' + formatMoney(total, currency);
  }
}

function selectedItem(element) {
  var variant = readVariant(element);
  return {
    sku: (variant && variant.sku) || element.dataset.wgSku || '',
    title: element.dataset.wgProductTitle || t('product', 'Product'),
    price: variant && variant.price ? variant.price : element.dataset.wgPrice || '',
    currency: element.dataset.wgCurrency || 'IRR',
    quantity: readQuantity(element),
    variantId: variant ? variant.id : '',
    variantLabel: variant ? variant.label : ''
  };
}

// Adds the selected product (and variant) to the cart; the same SKU again
// raises its quantity instead of adding a second row.
function addToCart(element) {
  var item = selectedItem(element);
  if (!item.sku) {
    return;
  }
  var cart = readCart();
  var existing = cart.items.filter(function (entry) {
    return entry.sku === item.sku;
  })[0];
  if (existing) {
    existing.quantity += item.quantity;
    existing.price = item.price;
  } else {
    cart.items.push(item);
  }
  writeCart(cart);
  refreshCarts();
}

// Only WHAT and HOW MANY are sent; the runtime prices the order from its own
// catalog, reserves the stock and rejects client-supplied prices.
// Why the runtime refused a coupon (the "reason" of an invalid_coupon reply).
function couponMessage(body) {
  var reason = (body && body.reason) || 'not_found';
  var messages = {
    not_found: t('coupon_not_found', 'This coupon code is not valid.'),
    inactive: t('coupon_inactive', 'This coupon is no longer active.'),
    not_started: t('coupon_not_started', 'This coupon is not valid yet.'),
    expired: t('coupon_expired', 'This coupon has expired.'),
    used_up: t('coupon_used_up', 'This coupon has been used up.'),
    below_minimum: t('coupon_below_minimum', 'Your order is below this coupon\'s minimum.'),
    currency_mismatch: t('coupon_currency_mismatch', 'This coupon is for another currency.')
  };
  var text = messages[reason] || messages.not_found;
  if (reason === 'below_minimum' && body.minimum !== undefined && body.currency) {
    text += ' ' + t('coupon_minimum', 'Minimum order:') + ' ' + formatMoney(body.minimum, body.currency);
  }
  return text;
}

function runtimeFetch(element, path, payload) {
  return getRuntimeConfig().then(function (runtimeConfig) {
    var target = findRuntimeTarget(runtimeConfig, element.dataset.wgRuntimeTarget || '');
    if (!target || !target.public_base_url) {
      throw new Error(t('runtime_not_configured', 'Runtime target is not configured'));
    }
    return fetch(target.public_base_url.replace(/\/$/, '') + path, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(payload)
    });
  });
}

// Ask the runtime what the cart pays with a coupon. Only the code and the
// SKUs/quantities are sent; the runtime works out every amount itself.
function checkCoupon(element, lines, code) {
  return runtimeFetch(element, '/coupons/check', { coupon: code, lines: lines }).then(function (response) {
    return response.json().catch(function () { return {}; }).then(function (body) {
      if (response.ok) {
        return body;
      }
      if (body && body.code === 'invalid_coupon') {
        throw new Error(couponMessage(body));
      }
      throw new Error(t('coupon_check_failed', 'The coupon could not be checked. Try again.'));
    });
  });
}

function startCheckout(element, lines, metadata, coupon) {
  var payload = {
    metadata: metadata || {},
    success_url: resolveUrl(element.dataset.wgSuccessUrl || WG_BASE_PATH + '/order-confirmed/'),
    failure_url: resolveUrl(element.dataset.wgFailureUrl || WG_BASE_PATH + '/payment-not-completed/'),
    status_url: resolveUrl(element.dataset.wgStatusUrl || WG_BASE_PATH + '/order-status/'),
    lines: lines
  };
  if (coupon) {
    payload.coupon = coupon;
  }
  return runtimeFetch(element, '/checkout/session', payload).then(function (response) {
    if (response.status === 409) {
      return response.json().then(function (body) {
        var left = Object.keys((body && body.available) || {}).map(function (sku) {
          return sku + ' (' + formatNumber(body.available[sku]) + ')';
        });
        throw new Error(t('out_of_stock', 'Not enough stock left for:') + ' ' + left.join('، '));
      });
    }
    if (response.status === 400) {
      return response.json().catch(function () { return {}; }).then(function (body) {
        if (body && body.code === 'invalid_coupon') {
          throw new Error(couponMessage(body));
        }
        if (body && body.metadata && payload.metadata.customer_email) {
          throw new Error(t('email_invalid', 'Check the e-mail address.'));
        }
        throw new Error(t('checkout_request_failed', 'Checkout request failed'));
      });
    }
    if (!response.ok) {
      throw new Error(t('checkout_request_failed', 'Checkout request failed'));
    }
    return response.json();
  }).then(function (result) {
    if (result && result.order_id) {
      try {
        window.localStorage.setItem('wg-last-order-id', result.order_id);
      } catch (error) {
        /* ignore localStorage failures */
      }
    }
    if (!result || !result.redirect_url) {
      throw new Error(t('checkout_missing_redirect', 'Checkout response missing redirect_url'));
    }
    return result;
  });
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
          item.setAttribute('aria-pressed', 'false');
        });
        thumb.classList.add('is-active');
        thumb.setAttribute('aria-pressed', 'true');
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
  var buyNow = element.querySelector('[data-buy-now]') || element.querySelector('button:not([data-add-to-cart])');
  var addButton = element.querySelector('[data-add-to-cart]');
  if (!buyNow && !addButton) {
    return;
  }

  mountProductPanel(element);

  if (addButton) {
    addButton.addEventListener('click', function () {
      addToCart(element);
      setCheckoutFeedback(element, t('cart_added', 'Added to cart.'), false);
    });
  }

  if (buyNow) {
    // "Buy now" checks out just this product; the cart is left as it is.
    buyNow.addEventListener('click', function () {
      var item = selectedItem(element);
      buyNow.disabled = true;
      setCheckoutFeedback(element, t('checkout_creating', 'Creating checkout session...'), false);
      startCheckout(element, [{ sku: item.sku, quantity: item.quantity }]).then(function (result) {
        window.location.href = result.redirect_url;
      }).catch(function (error) {
        setCheckoutFeedback(element, error.message || t('checkout_failed', 'Checkout failed'), true);
        buyNow.disabled = false;
      });
    });
  }

  element.dataset.wgCheckoutMounted = 'true';
}

function appendText(parent, tag, className, text) {
  var node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  parent.appendChild(node);
  return node;
}

// Card-to-card: the shopper sees where to transfer and how much, and enters
// nothing. Only the seller confirms the payment, in the panel.
function renderPaymentInstructions(result, payload) {
  var instructions = (payload.metadata && payload.metadata.payment_instructions) || {};
  var box = document.createElement('section');
  box.className = 'wg-commerce-payment';
  appendText(box, 'h3', 'wg-commerce-payment__title', t('pay_title', 'Pay by card-to-card'));
  appendText(box, 'p', 'wg-commerce-payment__amount',
    t('pay_amount', 'Amount to transfer:') + ' ' + formatMoney(payload.total_amount, payload.currency));
  var fields = [
    ['card_number', t('pay_card_number', 'Card number')],
    ['account_holder', t('pay_account_holder', 'Account holder')],
    ['bank_name', t('pay_bank', 'Bank')]
  ];
  var list = document.createElement('dl');
  list.className = 'wg-commerce-payment__details';
  fields.forEach(function (field) {
    if (!instructions[field[0]]) {
      return;
    }
    appendText(list, 'dt', '', field[1]);
    var value = appendText(list, 'dd', '', instructions[field[0]]);
    if (field[0] === 'card_number') {
      value.setAttribute('dir', 'ltr');
    }
  });
  box.appendChild(list);
  if (instructions.instructions) {
    appendText(box, 'p', 'wg-commerce-payment__note', instructions.instructions);
  }
  appendText(box, 'p', 'wg-commerce-payment__reference',
    t('pay_reference', 'Write this order number in the transfer description:') + ' ' + payload.order_id);
  appendText(box, 'p', 'wg-commerce-payment__confirm',
    t('pay_seller_confirms', 'You do not need to enter anything here. The seller checks the transfer and confirms it; this page then shows the order as paid.'));
  result.appendChild(box);
}

function renderOrderStatus(element, payload) {
  var result = element.querySelector('[data-order-status-result]');
  if (!result) {
    return;
  }
  result.textContent = '';
  if (!payload) {
    result.textContent = t('order_not_found', 'Order not found.');
    return;
  }
  appendText(result, 'p', 'wg-commerce-order__summary',
    t('order_number', 'Order number') + ': ' + payload.order_id + ' - ' + t('status_' + payload.status, payload.status));
  if (payload.created_at) {
    appendText(result, 'p', 'wg-commerce-order__date', t('order_date', 'Ordered on') + ': ' + formatDate(payload.created_at, true));
  }
  var lines = Array.isArray(payload.lines) ? payload.lines : [];
  if (lines.length) {
    var list = document.createElement('ul');
    list.className = 'wg-commerce-order__lines';
    lines.forEach(function (line) {
      appendText(list, 'li', 'wg-commerce-order__line',
        line.title + ' \u00d7' + formatNumber(line.quantity) + ' - ' + formatMoney(Number(line.price || 0) * Number(line.quantity || 0), line.currency));
    });
    result.appendChild(list);
  }
  if (payload.coupon_code && Number(payload.discount_amount || 0) > 0) {
    appendText(result, 'p', 'wg-commerce-order__discount',
      t('coupon_discount', 'Discount') + ' (' + payload.coupon_code + '): \u2212' + formatMoney(payload.discount_amount, payload.currency));
  }
  if (payload.total_amount !== undefined) {
    appendText(result, 'p', 'wg-commerce-order__total',
      t('order_total', 'Total') + ': ' + formatMoney(payload.total_amount, payload.currency));
  }
  if (payload.awaiting_seller_confirmation) {
    renderPaymentInstructions(result, payload);
  }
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

function readCoupon(element) {
  var input = element.querySelector('[data-cart-coupon]');
  return input && input.value ? input.value.trim() : '';
}

function setCouponFeedback(element, text, isError) {
  var feedback = element.querySelector('[data-cart-coupon-feedback]');
  if (!feedback) {
    return;
  }
  feedback.textContent = text || '';
  feedback.style.color = isError ? '#8d1f1f' : '';
  var input = element.querySelector('[data-cart-coupon]');
  if (input) {
    if (isError) {
      input.setAttribute('aria-invalid', 'true');
    } else {
      input.removeAttribute('aria-invalid');
    }
  }
}

// The preview is only informative: checkout checks the coupon again.
function mountCoupon(element) {
  var apply = element.querySelector('[data-cart-coupon-apply]');
  var input = element.querySelector('[data-cart-coupon]');
  if (!apply || !input) {
    return;
  }
  function run() {
    var code = readCoupon(element);
    var cart = readCart();
    if (!code) {
      setCouponFeedback(element, '', false);
      return;
    }
    if (!cart.items.length) {
      setCouponFeedback(element, t('cart_empty', 'Your cart is empty.'), true);
      return;
    }
    apply.disabled = true;
    setCouponFeedback(element, t('coupon_checking', 'Checking the coupon...'), false);
    checkCoupon(element, cartLines(cart), code).then(function (result) {
      setCouponFeedback(element,
        t('coupon_applied', 'Coupon applied.') + ' ' +
        t('coupon_discount', 'Discount') + ': ' + formatMoney(result.discount_amount, result.currency) + ' - ' +
        t('coupon_new_subtotal', 'Items after discount:') + ' ' + formatMoney(result.subtotal_after_discount, result.currency),
        false);
    }).catch(function (error) {
      setCouponFeedback(element, error.message, true);
    }).then(function () {
      apply.disabled = false;
    });
  }
  apply.addEventListener('click', run);
  input.addEventListener('keydown', function (event) {
    if (event.key === 'Enter') {
      event.preventDefault();
      run();
    }
  });
  input.addEventListener('input', function () {
    setCouponFeedback(element, '', false);
  });
}

function mountCart(element) {
  if (element.dataset.cartMounted === 'true') {
    return;
  }
  renderCart(element);
  var checkout = element.querySelector('[data-cart-checkout]');
  if (checkout) {
    checkout.addEventListener('click', function () {
      var cart = readCart();
      if (!cart.items.length) {
        return;
      }
      checkout.disabled = true;
      setCheckoutFeedback(element, t('checkout_creating', 'Creating checkout session...'), false);
      // Optional: where the order e-mails go (when the shop sends them).
      var emailInput = element.querySelector('[data-cart-email]');
      var email = emailInput && emailInput.value ? emailInput.value.trim() : '';
      startCheckout(element, cartLines(cart), email ? { customer_email: email } : {}, readCoupon(element)).then(function (result) {
        // The order now holds these items; start a fresh cart.
        writeCart({ items: [] });
        window.location.href = result.redirect_url;
      }).catch(function (error) {
        setCheckoutFeedback(element, error.message || t('checkout_failed', 'Checkout failed'), true);
        checkout.disabled = false;
      });
    });
  }
  mountCoupon(element);
  // Another tab changed the cart.
  window.addEventListener('storage', function (event) {
    if (event.key === 'wg-cart') {
      renderCart(element);
      setCouponFeedback(element, '', false);
    }
  });
  element.dataset.cartMounted = 'true';
}

wg.register('commerce/checkout_button', mountCheckoutButton);
wg.register('commerce/order_status', mountOrderStatus);
wg.register('commerce/cart', mountCart);
wg.onReady(mountProductGallery);
