"""
Kumpulan fungsi akses database, sekarang lewat Supabase client (REST API)
menggantikan raw SQL mysql-connector. Signature semua fungsi publik tetap
sama supaya app.py / auth.py / payment.py tidak perlu diubah.
"""
from datetime import datetime, timedelta, timezone
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
import secrets
from config import get_supabase


def _parse_ts(value):
    """Parse timestamp string dari Supabase (ISO 8601) jadi datetime timezone-aware."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return value


# ---------------------------------------------------------------------------
# USER
# ---------------------------------------------------------------------------
class User(UserMixin):
    """Wrapper supaya row user dari Supabase bisa dipakai oleh Flask-Login."""

    def __init__(self, row):
        self.id = row["id"]
        self.name = row["name"]
        self.email = row["email"]
        self.password_hash = row["password_hash"]
        self.role = row["role"]
        self.premium_until = _parse_ts(row.get("premium_until"))

    def get_id(self):
        # Flask-Login menyimpan id sebagai string di session.
        return str(self.id)

    @property
    def is_premium(self):
        """User dianggap premium hanya jika role=premium DAN belum expired."""
        if self.role != "premium":
            return False
        if self.premium_until is None:
            return False
        return datetime.now(timezone.utc) <= self.premium_until

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


def create_user(name, email, password):
    supabase = get_supabase()
    password_hash = generate_password_hash(password)
    res = (
        supabase.table("users")
        .insert({"name": name, "email": email, "password_hash": password_hash, "role": "free"})
        .execute()
    )
    return res.data[0]["id"]


def get_user_by_email(email):
    supabase = get_supabase()
    res = supabase.table("users").select("*").eq("email", email).limit(1).execute()
    rows = res.data
    return User(rows[0]) if rows else None


def get_user_by_id(user_id):
    supabase = get_supabase()
    res = supabase.table("users").select("*").eq("id", _to_int(user_id)).limit(1).execute()
    rows = res.data
    return User(rows[0]) if rows else None


def upgrade_user_to_premium(user_id, duration_days):
    """Dipanggil setelah pembayaran Tripay berhasil (status = PAID)."""
    supabase = get_supabase()

    # Kalau user masih premium & belum expired, perpanjang dari tanggal expired lama.
    res = supabase.table("users").select("premium_until").eq("id", user_id).limit(1).execute()
    rows = res.data
    now = datetime.now(timezone.utc)
    current_expiry = _parse_ts(rows[0]["premium_until"]) if rows else None
    start = current_expiry if current_expiry and current_expiry > now else now
    new_expiry = start + timedelta(days=duration_days)

    supabase.table("users").update(
        {"role": "premium", "premium_until": new_expiry.isoformat()}
    ).eq("id", user_id).execute()
    return new_expiry


# ---------------------------------------------------------------------------
# URLS
# ---------------------------------------------------------------------------
def count_active_links(user_id):
    supabase = get_supabase()
    res = supabase.table("urls").select("id", count="exact").eq("user_id", user_id).execute()
    return res.count or 0


def code_exists(code):
    supabase = get_supabase()
    res = supabase.table("urls").select("id").eq("short_code", code).limit(1).execute()
    return len(res.data) > 0


def create_url(user_id, original_url, short_code, is_custom_alias=False, custom_domain=None):
    supabase = get_supabase()
    payload = {
        "user_id": user_id,
        "original_url": original_url,
        "short_code": short_code,
        "is_custom_alias": is_custom_alias,
    }
    if custom_domain:
        payload["custom_domain"] = custom_domain.lower().strip()
    supabase.table("urls").insert(payload).execute()


def get_url_by_code(code, domain=None):
    """Ambil URL berdasarkan short_code.

    Jika `domain` disediakan (host header dari custom domain request),
    cari link yang memiliki custom_domain cocok.
    Jika `domain` None, cari link dengan custom_domain = NULL (sniplink default).
    """
    supabase = get_supabase()
    query = supabase.table("urls").select("*").eq("short_code", code)
    if domain:
        query = query.eq("custom_domain", domain.lower().strip())
    else:
        query = query.is_("custom_domain", "null")
    res = query.limit(1).execute()
    rows = res.data
    return rows[0] if rows else None


def get_url_by_code_for_user(code, user_id):
    supabase = get_supabase()
    res = (
        supabase.table("urls")
        .select("*")
        .eq("short_code", code)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    rows = res.data
    return rows[0] if rows else None


def delete_url_for_user(code, user_id):
    supabase = get_supabase()
    res = (
        supabase.table("urls")
        .delete()
        .eq("short_code", code)
        .eq("user_id", user_id)
        .execute()
    )
    return len(res.data) > 0


def update_url_original_for_user(code, user_id, original_url):
    supabase = get_supabase()
    res = (
        supabase.table("urls")
        .update({"original_url": original_url})
        .eq("short_code", code)
        .eq("user_id", user_id)
        .execute()
    )
    return len(res.data) > 0


def rename_url_for_user(old_code, user_id, new_code):
    """Ganti short_code sebuah link. Statistik klik tetap terjaga karena
    click_logs berelasi ke url.id bukan ke short_code."""
    supabase = get_supabase()
    res = (
        supabase.table("urls")
        .update({"short_code": new_code})
        .eq("short_code", old_code)
        .eq("user_id", user_id)
        .execute()
    )
    return len(res.data) > 0


def get_urls_for_user(user_id):
    supabase = get_supabase()
    res = (
        supabase.table("urls")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return res.data


def register_click(code, ip_address=None, user_agent=None, referrer=None, domain=None):
    supabase = get_supabase()
    query = supabase.table("urls").select("id, clicks").eq("short_code", code)
    if domain:
        query = query.eq("custom_domain", domain.lower().strip())
    else:
        query = query.is_("custom_domain", "null")
    res = query.limit(1).execute()
    rows = res.data
    if not rows:
        return

    url_id = rows[0]["id"]
    current_clicks = rows[0]["clicks"] or 0
    # Catatan: increment ini tidak atomik (read-then-write). Untuk trafik tinggi,
    # lebih aman pakai Postgres function (RPC) yang melakukan `clicks = clicks + 1`
    # langsung di database.
    supabase.table("urls").update({"clicks": current_clicks + 1}).eq("id", url_id).execute()

    # Detail log klik disimpan untuk semua user; hanya DITAMPILKAN ke premium.
    supabase.table("click_logs").insert(
        {
            "url_id": url_id,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "referrer": referrer,
        }
    ).execute()


def get_click_logs(url_id, limit=100):
    supabase = get_supabase()
    res = (
        supabase.table("click_logs")
        .select("*")
        .eq("url_id", url_id)
        .order("clicked_at", desc=True)
        .limit(limit)
        .execute()
    )
    return res.data


# ---------------------------------------------------------------------------
# CUSTOM DOMAINS (fitur premium)
# ---------------------------------------------------------------------------
def add_custom_domain(user_id, domain):
    """Daftarkan custom domain baru untuk user premium.
    Return dict row yang baru dibuat, atau None jika domain sudah terdaftar.
    """
    supabase = get_supabase()
    domain = domain.lower().strip()
    # Cek apakah domain sudah ada
    existing = supabase.table("custom_domains").select("id").eq("domain", domain).limit(1).execute()
    if existing.data:
        return None
    token = secrets.token_hex(16)  # 32-char hex token untuk TXT record DNS
    res = supabase.table("custom_domains").insert({
        "user_id": user_id,
        "domain": domain,
        "verify_token": token,
        "is_verified": False,
    }).execute()
    return res.data[0] if res.data else None


def get_domains_for_user(user_id):
    """List semua custom domain milik user."""
    supabase = get_supabase()
    res = (
        supabase.table("custom_domains")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return res.data


def get_domain_by_id(domain_id, user_id):
    """Ambil single domain milik user tertentu."""
    supabase = get_supabase()
    res = (
        supabase.table("custom_domains")
        .select("*")
        .eq("id", _to_int(domain_id))
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


def get_domain_by_host(host):
    """Cari custom domain yang sudah terverifikasi berdasarkan Host header.
    Dipakai di route redirect untuk mendeteksi request dari custom domain.
    """
    supabase = get_supabase()
    # Hilangkan port jika ada (misal "go.mybrand.com:5000" -> "go.mybrand.com")
    host_clean = host.split(":")[0].lower()
    res = (
        supabase.table("custom_domains")
        .select("*")
        .eq("domain", host_clean)
        .eq("is_verified", True)
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


def verify_custom_domain(domain_id, user_id, bypass=False):
    """Tandai domain sebagai terverifikasi.

    Jika bypass=True (hanya untuk dev mode), langsung verifikasi tanpa cek DNS.
    Jika bypass=False, lakukan pengecekan TXT record DNS.
    Return (success: bool, message: str).
    """
    supabase = get_supabase()
    row = get_domain_by_id(domain_id, user_id)
    if not row:
        return False, "Domain tidak ditemukan atau bukan milik Anda."
    if row["is_verified"]:
        return True, "Domain sudah terverifikasi."

    if not bypass:
        verified = _check_dns_txt(row["domain"], row["verify_token"])
        if not verified:
            return False, (
                f"TXT record belum ditemukan. Pastikan Anda sudah menambahkan:\n"
                f"Name: @ (atau subdomain Anda)\n"
                f"Type: TXT\n"
                f"Value: sniplink-verify={row['verify_token']}"
            )

    supabase.table("custom_domains").update({"is_verified": True}).eq("id", row["id"]).execute()
    return True, "Domain berhasil diverifikasi!"


def _check_dns_txt(domain, token):
    """Cek apakah domain memiliki TXT record 'sniplink-verify=<token>'."""
    try:
        import dns.resolver
        expected = f"sniplink-verify={token}"
        answers = dns.resolver.resolve(domain, "TXT")
        for rdata in answers:
            for txt_string in rdata.strings:
                if txt_string.decode("utf-8", errors="ignore").strip() == expected:
                    return True
    except Exception:
        pass
    return False


def delete_custom_domain(domain_id, user_id):
    """Hapus custom domain milik user. Juga set custom_domain=NULL pada urls terkait."""
    supabase = get_supabase()
    row = get_domain_by_id(domain_id, user_id)
    if not row:
        return False
    # Hapus referensi di tabel urls (set ke NULL)
    supabase.table("urls").update({"custom_domain": None}).eq(
        "custom_domain", row["domain"]
    ).execute()
    # Hapus domain
    res = (
        supabase.table("custom_domains")
        .delete()
        .eq("id", row["id"])
        .eq("user_id", user_id)
        .execute()
    )
    return len(res.data) > 0


# ---------------------------------------------------------------------------
# PAYMENTS
# ---------------------------------------------------------------------------
def create_payment(user_id, order_id, amount, snap_token=None):
    supabase = get_supabase()
    supabase.table("payments").insert(
        {
            "user_id": user_id,
            "order_id": order_id,
            "amount": amount,
            "snap_token": snap_token,
        }
    ).execute()


def update_payment_status(order_id, status, payment_type=None):
    supabase = get_supabase()
    update_data = {"status": status, "payment_type": payment_type}
    if status == "success":
        update_data["paid_at"] = datetime.now(timezone.utc).isoformat()
    supabase.table("payments").update(update_data).eq("order_id", order_id).execute()


def get_payment_by_order_id(order_id):
    supabase = get_supabase()
    res = supabase.table("payments").select("*").eq("order_id", order_id).limit(1).execute()
    rows = res.data
    return rows[0] if rows else None


def get_payments_for_user(user_id):
    supabase = get_supabase()
    res = (
        supabase.table("payments")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return res.data
