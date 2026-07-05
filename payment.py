import hmac
import hashlib
import time
import uuid
import requests
from flask import Blueprint, render_template, redirect, url_for, flash, current_app, request, jsonify
from flask_login import login_required, current_user

from models import (
    create_payment,
    update_payment_status,
    get_payment_by_order_id,
    upgrade_user_to_premium,
    get_payments_for_user,
)

payment_bp = Blueprint("payment", __name__)


# ---------------------------------------------------------------------------
# Helper Tripay
# ---------------------------------------------------------------------------
def _tripay_headers():
    return {"Authorization": f"Bearer {current_app.config['TRIPAY_API_KEY']}"}


def _create_signature(merchant_ref, amount):
    """Signature untuk closed transaction: HMAC-SHA256(merchant_code + merchant_ref + amount)."""
    merchant_code = current_app.config["TRIPAY_MERCHANT_CODE"]
    private_key = current_app.config["TRIPAY_PRIVATE_KEY"]
    message = f"{merchant_code}{merchant_ref}{amount}"
    return hmac.new(private_key.encode(), message.encode(), hashlib.sha256).hexdigest()


def get_active_payment_channels():
    """Ambil daftar metode pembayaran yang aktif di akun Tripay (VA, e-wallet, retail, dll)."""
    base_url = current_app.config["TRIPAY_BASE_URL"]
    try:
        res = requests.get(
            f"{base_url}/merchant/payment-channel",
            headers=_tripay_headers(),
            timeout=10,
        )
        res.raise_for_status()
        data = res.json()
        channels = data.get("data", [])
        return [c for c in channels if c.get("active")]
    except Exception:
        return []


@payment_bp.route("/pricing")
def pricing():
    channels = get_active_payment_channels()
    return render_template(
        "pricing.html",
        price=current_app.config["PREMIUM_PRICE"],
        duration=current_app.config["PREMIUM_DURATION_DAYS"],
        channels=channels,
    )


@payment_bp.route("/payment/create", methods=["POST"])
@login_required
def create_transaction():
    if current_user.is_premium:
        flash("Kamu sudah menjadi user premium.", "info")
        return redirect(url_for("dashboard"))

    method = request.form.get("method")
    phone = request.form.get("phone", "").strip()

    if not method:
        flash("Pilih metode pembayaran terlebih dahulu.", "error")
        return redirect(url_for("payment.pricing"))
    if not phone:
        flash("Nomor HP wajib diisi untuk pembayaran.", "error")
        return redirect(url_for("payment.pricing"))

    merchant_ref = f"PREMIUM-{current_user.id}-{uuid.uuid4().hex[:8]}"
    amount = current_app.config["PREMIUM_PRICE"]
    duration = current_app.config["PREMIUM_DURATION_DAYS"]

    payload = {
        "method": method,
        "merchant_ref": merchant_ref,
        "amount": amount,
        "customer_name": current_user.name,
        "customer_email": current_user.email,
        "customer_phone": phone,
        "order_items": [
            {
                "sku": "PREMIUM-SUB",
                "name": f"Langganan Premium ({duration} hari)",
                "price": amount,
                "quantity": 1,
            }
        ],
        "callback_url": url_for("payment.callback", _external=True),
        "return_url": url_for("payment.finish", _external=True),
        "expired_time": int(time.time()) + (24 * 60 * 60),  # 24 jam
        "signature": _create_signature(merchant_ref, amount),
    }

    base_url = current_app.config["TRIPAY_BASE_URL"]
    try:
        res = requests.post(
            f"{base_url}/transaction/create",
            headers=_tripay_headers(),
            json=payload,
            timeout=15,
        )
        result = res.json()
    except Exception as e:
        flash(f"Gagal menghubungi Tripay: {e}", "error")
        return redirect(url_for("payment.pricing"))

    if not result.get("success"):
        flash(f"Gagal membuat transaksi: {result.get('message', 'unknown error')}", "error")
        return redirect(url_for("payment.pricing"))

    data = result["data"]
    create_payment(current_user.id, merchant_ref, amount, snap_token=data.get("reference"))

    # Arahkan user ke halaman instruksi pembayaran Tripay (checkout_url)
    return redirect(data["checkout_url"])


@payment_bp.route("/payment/finish")
@login_required
def finish():
    """Halaman redirect setelah user selesai di halaman pembayaran Tripay.
    Status final tetap ditentukan oleh webhook /payment/callback, bukan halaman ini,
    karena user bisa saja menutup tab sebelum redirect kembali."""
    flash("Terima kasih! Status pembayaran akan segera diperbarui otomatis.", "info")
    return redirect(url_for("dashboard"))


@payment_bp.route("/payment/callback", methods=["POST"])
def callback():
    """Webhook server-to-server dari Tripay. Daftarkan URL ini di dashboard Tripay
    pada menu Merchant > Pengaturan Merchant > URL Callback."""
    private_key = current_app.config["TRIPAY_PRIVATE_KEY"]
    raw_body = request.get_data()  # HARUS pakai raw bytes, bukan JSON yang di-parse ulang

    incoming_signature = request.headers.get("X-Callback-Signature", "")
    expected_signature = hmac.new(private_key.encode(), raw_body, hashlib.sha256).hexdigest()

    if not hmac.compare_digest(incoming_signature, expected_signature):
        return jsonify({"success": False, "message": "Invalid signature"}), 403

    event = request.headers.get("X-Callback-Event", "")
    if event != "payment_status":
        return jsonify({"success": False, "message": f"Unrecognized event: {event}"}), 400

    payload = request.get_json(silent=True) or {}
    merchant_ref = payload.get("merchant_ref")
    status = payload.get("status")  # PAID, UNPAID, EXPIRED, FAILED, REFUND
    payment_method = payload.get("payment_method_code") or payload.get("payment_method")

    payment = get_payment_by_order_id(merchant_ref)
    if payment is None:
        return jsonify({"success": False, "message": "Transaksi tidak ditemukan"}), 404

    if status == "PAID":
        update_payment_status(merchant_ref, "success", payment_method)
        upgrade_user_to_premium(payment["user_id"], current_app.config["PREMIUM_DURATION_DAYS"])
    elif status in ("EXPIRED", "FAILED", "REFUND"):
        update_payment_status(merchant_ref, "failed", payment_method)
    else:  # UNPAID / masih menunggu
        update_payment_status(merchant_ref, "pending", payment_method)

    return jsonify({"success": True}), 200


@payment_bp.route("/payment/history")
@login_required
def history():
    payments = get_payments_for_user(current_user.id)
    return render_template("payment_history.html", payments=payments)
