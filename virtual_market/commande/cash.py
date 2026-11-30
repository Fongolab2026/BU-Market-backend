"""Service-to-service bridge to the BU-Market Cash wallet ledger."""
import json
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.contrib.auth import get_user_model
from django.conf import settings
from django.db.models import Q
from rest_framework.exceptions import APIException, ValidationError


class CashServiceUnavailable(APIException):
    status_code = 503
    default_detail = "Le portefeuille BU-Market Cash est temporairement indisponible."
    default_code = "cash_unavailable"


class WalletPaymentRequired(APIException):
    status_code = 402
    default_detail = "Solde insuffisant pour confirmer cette commande."
    default_code = "insufficient_wallet_balance"


def _cash_request(path, payload):
    base_url = settings.BU_MARKET_CASH_API_URL.rstrip("/")
    service_token = settings.BU_MARKET_CASH_SERVICE_TOKEN
    if not base_url or not service_token:
        raise CashServiceUnavailable("Configurez BU_MARKET_CASH_API_URL et BU_MARKET_CASH_SERVICE_TOKEN.")
    request = Request(
        f"{base_url}{path}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-BU-Market-Cash-Service-Token": service_token,
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=settings.BU_MARKET_CASH_TIMEOUT) as response:
            body = response.read()
            status_code = response.status
    except HTTPError as exc:
        status_code = exc.code
        body = exc.read()
    except (URLError, TimeoutError, OSError) as exc:
        raise CashServiceUnavailable() from exc

    try:
        data = json.loads(body.decode("utf-8")) if body else {}
    except (UnicodeDecodeError, ValueError) as exc:
        raise CashServiceUnavailable("Réponse invalide du service Cash.") from exc
    if not isinstance(data, dict):
        raise CashServiceUnavailable("Réponse invalide du service Cash.")
    if status_code == 402 or "solde insuffisant" in str(data).lower():
        raise WalletPaymentRequired(data.get("detail", WalletPaymentRequired.default_detail))
    if not 200 <= status_code < 300:
        if status_code in (400, 409):
            raise ValidationError(data)
        raise CashServiceUnavailable(data.get("detail", "Le paiement Cash a été refusé."))
    return data


def marketplace_profile(user):
    return {
        "id": user.pk,
        "role": user.role,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "phone": user.phone,
        "shop_name": user.shop_display_name if user.role == "seller" else "",
        "is_active": user.is_active and user.status == "active",
    }


def pay_order(order):
    merchant_totals = {}
    merchants = {}
    for item in order.items.select_related("seller"):
        if item.seller_id is None or item.seller.role != "seller":
            raise ValidationError({"payment": "Un article ne possède pas de commerçant valide."})
        subtotal = Decimal(item.subtotal)
        if subtotal != subtotal.to_integral_value():
            raise ValidationError({"payment": "Les montants doivent être des francs burundais entiers."})
        merchants[item.seller_id] = item.seller
        merchant_totals[item.seller_id] = merchant_totals.get(item.seller_id, 0) + int(subtotal)
    allocations = [
        {
            "merchant": marketplace_profile(merchants[seller_id]),
            "amount": amount,
        }
        for seller_id, amount in merchant_totals.items()
    ]
    User = get_user_model()
    platform_admin = User.objects.filter(
        Q(role__in=("admin", "superadmin")) | Q(is_superuser=True)
    ).order_by("-is_superuser", "id").first()
    if platform_admin is None:
        raise CashServiceUnavailable("Aucun compte administrateur n'est configuré pour recevoir la commission.")
    admin_profile = marketplace_profile(platform_admin)
    admin_profile["role"] = "admin"
    return _cash_request(
        "/internal/marketplace/order-payment/",
        {
            "reference": f"bumarket:order:{order.pk}",
            "buyer": marketplace_profile(order.user),
            "allocations": allocations,
            "platform_admin": admin_profile,
        },
    )


def refund_order(order):
    if not order.cash_payment_reference:
        return None
    return _cash_request(
        "/internal/marketplace/order-refund/",
        {"reference": order.cash_payment_reference},
    )
