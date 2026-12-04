from __future__ import annotations

from typing import Any

from wg_runtime.runtime.audit import log_audit_event
from wg_runtime.runtime.models import Order


class InvalidTransitionError(ValueError):
    """Raised when an order cannot move from its current status to the target.

    Subclasses ``ValueError`` for backward compatibility; HTTP views map it to
    409 Conflict instead of letting it surface as a 500.
    """

    def __init__(self, current: str, target: str) -> None:
        super().__init__(f"Invalid order status transition '{current}' -> '{target}'.")
        self.current = current
        self.target = target


ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    Order.STATUS_DRAFT: {
        Order.STATUS_PENDING_PAYMENT,
        Order.STATUS_CANCELLED,
        Order.STATUS_FAILED,
    },
    Order.STATUS_PENDING_PAYMENT: {
        Order.STATUS_PAID,
        Order.STATUS_FAILED,
        Order.STATUS_CANCELLED,
    },
    Order.STATUS_PAID: {
        Order.STATUS_FULFILLED,
        Order.STATUS_PARTIALLY_REFUNDED,
        Order.STATUS_REFUNDED,
    },
    Order.STATUS_FULFILLED: {
        Order.STATUS_PARTIALLY_REFUNDED,
        Order.STATUS_REFUNDED,
    },
    Order.STATUS_PARTIALLY_REFUNDED: {Order.STATUS_REFUNDED},
    Order.STATUS_REFUNDED: set(),
    Order.STATUS_CANCELLED: set(),
    Order.STATUS_FAILED: {Order.STATUS_PENDING_PAYMENT, Order.STATUS_CANCELLED},
}


def can_transition(current: str, target: str) -> bool:
    return current == target or target in ALLOWED_TRANSITIONS.get(current, set())


def transition_order_status(
    *,
    order: Order,
    next_status: str,
    actor: str = "system",
    reason: str = "",
    metadata: dict[str, Any] | None = None,
) -> Order:
    current = str(order.status)
    target = str(next_status).strip()
    if not target:
        raise ValueError("next_status cannot be empty")

    if current == target:
        return order

    if not can_transition(current, target):
        raise InvalidTransitionError(current, target)

    order.status = target
    order.save(update_fields=["status", "updated_at"])
    # Reserved stock follows the order: released on cancel, consumed when sent.
    from wg_runtime.runtime.inventory import apply_order_transition

    apply_order_transition(order, current, target, actor=actor[:192])
    # Order e-mails (off unless WG_EMAIL_NOTIFICATIONS): paid and shipped.
    from wg_runtime.runtime.emails import ORDER_PAID, ORDER_SHIPPED, queue_order_email

    if target == Order.STATUS_PAID:
        queue_order_email(order, ORDER_PAID)
    elif target == Order.STATUS_FULFILLED:
        queue_order_email(order, ORDER_SHIPPED)
    log_audit_event(
        action="order.status_transition",
        actor=actor[:192],
        model_name="Order",
        object_id=str(order.pk),
        description=f"Order {order.order_id} transitioned from {current} to {target}.",
        metadata={
            "source": "runtime",
            "from_status": current,
            "to_status": target,
            "reason": reason,
            **(metadata or {}),
        },
    )
    return order
