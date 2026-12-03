---
title: Order Status
summary: Look up an order with its order number.
description: Look up the status of your Bazaar Atelier order.
date: 2026-04-04
type: order-status
layout: document
blocks:
  - type: commerce/order_status
    content:
      title: Check your order
      text: Enter the order number from your confirmation.
    settings:
      runtime_target: commerce-api
  - type: faq
    content:
      title: About order status
    items:
      - question: Where is my order number?
        answer: It is on the confirmation page and in the message we send after you pay.
      - question: My card-to-card payment is still pending. What now?
        answer: We confirm card-to-card payments by hand, usually within one business day. The status changes as soon as we do.
---

# Order Status

Your order moves from pending to paid to shipped. If something looks wrong, contact us with your order number.
