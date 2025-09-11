from django.core.mail import send_mail
from django.conf import settings


def send_order_status_email(order):
    if not order.user or not order.user.email:
        return False

    # build items summary
    items_text = "\n".join([
        f"- {item.product.name} (x{item.quantity}) @ ${item.price} = ${item.price * item.quantity}"
        for item in order.items.all()
    ])

    subject = f"Order #{order.id} Confirmation"
    message = (
        f"Hello {order.user.username},\n\n"
        f"Thank you for your order!\n\n"
        f"Order ID: {order.id}\n"
        f"Status: {order.status}\n"
        f"Total: ${order.total}\n\n"
        f"Items:\n{items_text}\n\n"
        f"We will notify you when your order status changes.\n\n"
        f"Best regards,\nYour Shop Team"
    )

    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [order.user.email],
        fail_silently=False,
    )
    return True
