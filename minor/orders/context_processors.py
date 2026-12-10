"""Context processor to inject server-validated cart count into templates."""
from .services import get_cart_summary


def cart_summary(request):
    if request.user.is_authenticated and request.user.role == 'student':
        summary = get_cart_summary(request.session)
        return {
            'cart_item_count': summary['item_count'],
            'cart_total_amount': summary['total_amount'],
        }
    return {'cart_item_count': 0, 'cart_total_amount': 0}
