import os
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()  # Membaca isi file .env

_supabase_client: "Client | None" = None


def get_supabase() -> Client:
    """Ambil (atau buat sekali lalu cache) instance Supabase client.

    PENTING: gunakan SERVICE ROLE KEY di sini (bukan anon key), karena semua
    otorisasi (cek milik siapa, cek limit, dsb) ditangani sendiri di kode
    Python ini, bukan lewat Row Level Security policy di Supabase.
    Service role key WAJIB hanya ada di server, jangan pernah dikirim ke
    browser/frontend.
    """
    global _supabase_client
    if _supabase_client is None:
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        if not url or not key:
            raise RuntimeError(
                "SUPABASE_URL dan SUPABASE_SERVICE_ROLE_KEY wajib diisi di .env"
            )
        _supabase_client = create_client(url, key)
    return _supabase_client


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "ganti-dengan-secret-key-yang-aman")
    BASE_URL = os.getenv("BASE_URL", "https://sniplink").rstrip("/")

    # --- Tripay ---
    TRIPAY_MERCHANT_CODE = os.getenv("TRIPAY_MERCHANT_CODE")
    TRIPAY_API_KEY = os.getenv("TRIPAY_API_KEY")
    TRIPAY_PRIVATE_KEY = os.getenv("TRIPAY_PRIVATE_KEY")
    TRIPAY_IS_PRODUCTION = os.getenv("TRIPAY_IS_PRODUCTION", "False") == "True"
    TRIPAY_BASE_URL = (
        "https://tripay.co.id/api"
        if TRIPAY_IS_PRODUCTION
        else "https://tripay.co.id/api-sandbox"
    )

    # --- Aturan Membership ---
    FREE_LINK_LIMIT = int(os.getenv("FREE_LINK_LIMIT", 10))   # maks link aktif untuk user free
    PREMIUM_PRICE = int(os.getenv("PREMIUM_PRICE", 49000))    # harga langganan (Rp)
    PREMIUM_DURATION_DAYS = int(os.getenv("PREMIUM_DURATION_DAYS", 30))
