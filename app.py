from flask import Flask, request, jsonify, redirect, render_template, url_for, flash
from flask_login import LoginManager, login_required, current_user
from urllib.parse import urlparse, urlunparse
import validators

from config import Config
from utils.code_generator import generate_short_code
from auth import auth_bp
from payment import payment_bp
from models import (
    get_user_by_id,
    count_active_links,
    code_exists,
    create_url,
    get_url_by_code,
    get_url_by_code_for_user,
    delete_url_for_user,
    rename_url_for_user,
    get_urls_for_user,
    register_click,
    get_click_logs,
    # Custom domain functions
    add_custom_domain,
    get_domains_for_user,
    get_domain_by_id,
    get_domain_by_host,
    verify_custom_domain,
    delete_custom_domain,
)

app = Flask(__name__)
app.config.from_object(Config)

# --- Flask-Login setup ---
login_manager = LoginManager(app)
login_manager.login_view = "auth.login"
login_manager.login_message = "Silakan login terlebih dahulu."


@login_manager.user_loader
def load_user(user_id):
    return get_user_by_id(user_id)


@login_manager.unauthorized_handler
def unauthorized():
    if request.path.startswith("/api/"):
        return jsonify({"error": "Silakan login terlebih dahulu."}), 401
    return redirect(url_for("auth.login"))


# --- Register blueprints ---
app.register_blueprint(auth_bp)
app.register_blueprint(payment_bp)


# --- Halaman utama ---
@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return render_template("index.html")


# --- Dashboard user (list link + status membership) ---
@app.route("/dashboard")
@login_required
def dashboard():
    links = get_urls_for_user(current_user.id)
    active_count = len(links)
    limit = None if current_user.is_premium else app.config["FREE_LINK_LIMIT"]
    domains = get_domains_for_user(current_user.id) if current_user.is_premium else []
    return render_template(
        "dashboard.html",
        links=links,
        active_count=active_count,
        limit=limit,
        is_premium=current_user.is_premium,
        custom_domains=domains,
        debug_mode=app.debug,
    )


# --- Statistik detail per link (publik untuk semua) ---
@app.route("/stats/<code>")
def link_stats(code):
    url_row = get_url_by_code(code)
    if url_row is None:
        return jsonify({"error": "Link tidak ditemukan"}), 404

    logs = get_click_logs(url_row["id"])
    return render_template("stats.html", url=url_row, logs=logs)


# --- Rute statistik umum: Arahkan ke link terbaru user ---
@app.route("/stats")
@login_required
def general_stats():
    links = get_urls_for_user(current_user.id)
    if not links:
        flash("Kamu belum membuat short link apa pun. Buat link pertama untuk melihat statistik!", "info")
        return redirect(url_for("dashboard"))
    return redirect(url_for("link_stats", code=links[0]["short_code"]))


# --- Endpoint: buat short link ---
def normalize_url(url):
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None

    netloc = parsed.hostname.lower()
    if parsed.port:
        if (parsed.scheme == "http" and parsed.port != 80) or (
            parsed.scheme == "https" and parsed.port != 443
        ):
            netloc = f"{netloc}:{parsed.port}"

    path = parsed.path or "/"
    return urlunparse((parsed.scheme.lower(), netloc, path, "", "", ""))


def build_short_url(code, custom_domain=None):
    """Bangun full short URL. Jika custom_domain disediakan, pakai itu sebagai base."""
    if custom_domain:
        # Deteksi scheme berdasarkan environment (http untuk dev, https untuk prod)
        scheme = "https" if not app.debug else "http"
        base = f"{scheme}://{custom_domain.rstrip('/')}"
    else:
        base = app.config.get("BASE_URL", "http://127.0.0.1:5000").rstrip("/")
    return f"{base}/{code}"


def is_self_redirect(original_url, code, custom_domain=None):
    normalized_original = normalize_url(original_url)
    normalized_short = normalize_url(build_short_url(code, custom_domain))
    return normalized_original is not None and normalized_original == normalized_short


def _get_request_domain():
    """Ambil domain dari Host header request.
    Return (domain_str, domain_row) jika custom domain terdeteksi,
    atau (None, None) jika bukan custom domain.
    """
    host = request.host or ""
    # Hosts yang dianggap "default" sniplink (localhost, 127.0.0.1, dsb.)
    default_hosts = {"localhost", "127.0.0.1"}
    host_clean = host.split(":")[0].lower()
    if host_clean in default_hosts:
        return None, None
    # Cek apakah host ini terdaftar sebagai custom domain yang terverifikasi
    domain_row = get_domain_by_host(host)
    if domain_row:
        return domain_row["domain"], domain_row
    return None, None


@app.route("/api/shorten", methods=["POST"])
@login_required
def shorten_url():
    data = request.get_json(silent=True) or {}
    original_url = (data.get("url") or "").strip()
    custom_alias = (data.get("custom_alias") or "").strip()
    custom_domain = (data.get("custom_domain") or "").strip().lower()

    # 1. Validasi URL
    if not original_url or not validators.url(original_url):
        return jsonify({"error": "URL tidak valid"}), 400

    # 2. Batasi jumlah link untuk user free
    if not current_user.is_premium:
        if count_active_links(current_user.id) >= app.config["FREE_LINK_LIMIT"]:
            return jsonify({
                "error": f"User free maksimal {app.config['FREE_LINK_LIMIT']} link aktif. "
                         f"Upgrade ke premium untuk link tanpa batas."
            }), 403

    # 3. Validasi custom domain (hanya untuk premium)
    resolved_domain = None
    if custom_domain:
        if not current_user.is_premium:
            return jsonify({"error": "Custom domain hanya tersedia untuk user premium."}), 403
        # Pastikan domain terdaftar dan terverifikasi milik user ini
        from models import get_domains_for_user
        user_domains = get_domains_for_user(current_user.id)
        matched = next(
            (d for d in user_domains if d["domain"] == custom_domain and d["is_verified"]),
            None
        )
        if not matched:
            return jsonify({
                "error": "Domain tidak ditemukan atau belum terverifikasi. "
                         "Tambahkan dan verifikasi domain Anda di bagian Custom Domain."
            }), 400
        resolved_domain = custom_domain

    # 4. Custom alias hanya untuk premium
    if custom_alias:
        if not current_user.is_premium:
            return jsonify({"error": "Custom alias hanya tersedia untuk user premium."}), 403
        if not custom_alias.replace("-", "").replace("_", "").isalnum():
            return jsonify({"error": "Alias hanya boleh berisi huruf, angka, tanda hubung (-), dan garis bawah (_)."}), 400
        if len(custom_alias) < 3:
            return jsonify({"error": "Alias minimal 3 karakter."}), 400
        if len(custom_alias) > 50:
            return jsonify({"error": "Alias maksimal 50 karakter."}), 400
        # Cek duplikat — tidak boleh sama persis (case-sensitive)
        if code_exists(custom_alias):
            return jsonify({"error": "Alias sudah dipakai orang lain, coba yang lain."}), 400
        if is_self_redirect(original_url, custom_alias, resolved_domain):
            return jsonify({"error": "Redirect loop terdeteksi: original_url tidak boleh mengarah ke short link itu sendiri."}), 400
        code = custom_alias
        is_custom = True
    else:
        # Generate kode unik, cek jika sudah ada di DB (looping sampai benar-benar unik)
        while True:
            code = generate_short_code()
            if not code_exists(code):
                break
        is_custom = False
        if is_self_redirect(original_url, code, resolved_domain):
            return jsonify({"error": "Redirect loop terdeteksi: original_url tidak boleh mengarah ke short link itu sendiri."}), 400

    # 5. Simpan ke database
    create_url(current_user.id, original_url, code, is_custom_alias=is_custom, custom_domain=resolved_domain)

    short_url = build_short_url(code, resolved_domain)
    return jsonify({"short_url": short_url}), 201


@app.route("/api/urls/<code>", methods=["DELETE"])
@login_required
def delete_short_url(code):
    deleted = delete_url_for_user(code, current_user.id)
    if not deleted:
        return jsonify({"error": "Link tidak ditemukan atau tidak milik Anda."}), 404
    return jsonify({"message": "Link dihapus."}), 200


@app.route("/api/urls/<code>/rename", methods=["PATCH"])
@login_required
def rename_short_url(code):
    """Rename alias sebuah short link. Hanya bisa dilakukan oleh pemilik link."""
    data = request.get_json(silent=True) or {}
    new_alias = (data.get("new_alias") or "").strip()

    if not new_alias:
        return jsonify({"error": "Alias baru tidak boleh kosong."}), 400
    if not new_alias.replace("-", "").replace("_", "").isalnum():
        return jsonify({"error": "Alias hanya boleh berisi huruf, angka, tanda hubung (-), dan garis bawah (_)."}), 400
    if len(new_alias) < 3:
        return jsonify({"error": "Alias minimal 3 karakter."}), 400
    if len(new_alias) > 50:
        return jsonify({"error": "Alias maksimal 50 karakter."}), 400

    # Pastikan link milik user ini
    url_row = get_url_by_code_for_user(code, current_user.id)
    if url_row is None:
        return jsonify({"error": "Link tidak ditemukan atau tidak milik Anda."}), 404

    # Jika alias sama persis, tidak perlu update
    if new_alias == code:
        return jsonify({"short_url": build_short_url(new_alias), "new_code": new_alias}), 200

    # Cek duplikat
    if code_exists(new_alias):
        return jsonify({"error": "Alias sudah dipakai, coba yang lain."}), 400

    # Lakukan rename via models
    renamed = rename_url_for_user(code, current_user.id, new_alias)
    if not renamed:
        return jsonify({"error": "Gagal merename link."}), 500

    short_url = build_short_url(new_alias)
    return jsonify({"short_url": short_url, "new_code": new_alias}), 200


# ---------------------------------------------------------------------------
# Custom Domain API Routes
# ---------------------------------------------------------------------------

@app.route("/api/domains", methods=["GET"])
@login_required
def list_domains():
    """List semua custom domain milik user yang sedang login."""
    if not current_user.is_premium:
        return jsonify({"error": "Fitur ini hanya untuk user premium."}), 403
    domains = get_domains_for_user(current_user.id)
    return jsonify({"domains": domains}), 200


@app.route("/api/domains", methods=["POST"])
@login_required
def create_domain():
    """Tambah custom domain baru untuk user premium."""
    if not current_user.is_premium:
        return jsonify({"error": "Fitur ini hanya untuk user premium."}), 403

    data = request.get_json(silent=True) or {}
    domain = (data.get("domain") or "").strip().lower()

    if not domain:
        return jsonify({"error": "Domain tidak boleh kosong."}), 400

    # Validasi format domain dasar
    import re
    domain_pattern = re.compile(
        r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$"
    )
    if not domain_pattern.match(domain):
        return jsonify({"error": "Format domain tidak valid. Contoh: go.mybrand.com"}), 400

    row = add_custom_domain(current_user.id, domain)
    if row is None:
        return jsonify({"error": "Domain sudah terdaftar (oleh Anda atau orang lain)."}), 400

    return jsonify({
        "message": "Domain berhasil ditambahkan.",
        "domain": row,
        "dns_instructions": {
            "type": "TXT",
            "name": "@",
            "value": f"sniplink-verify={row['verify_token']}",
            "note": "Tambahkan TXT record ini di provider DNS Anda, lalu klik Verifikasi."
        }
    }), 201


@app.route("/api/domains/<int:domain_id>/verify", methods=["POST"])
@login_required
def verify_domain(domain_id):
    """Verifikasi kepemilikan domain via DNS TXT record."""
    if not current_user.is_premium:
        return jsonify({"error": "Fitur ini hanya untuk user premium."}), 403

    data = request.get_json(silent=True) or {}
    bypass = data.get("bypass", False)

    # bypass hanya diizinkan saat debug mode aktif
    if bypass and not app.debug:
        bypass = False

    success, message = verify_custom_domain(domain_id, current_user.id, bypass=bypass)
    if success:
        return jsonify({"message": message}), 200
    return jsonify({"error": message}), 400


@app.route("/api/domains/<int:domain_id>", methods=["DELETE"])
@login_required
def remove_domain(domain_id):
    """Hapus custom domain milik user."""
    if not current_user.is_premium:
        return jsonify({"error": "Fitur ini hanya untuk user premium."}), 403

    deleted = delete_custom_domain(domain_id, current_user.id)
    if not deleted:
        return jsonify({"error": "Domain tidak ditemukan atau bukan milik Anda."}), 404
    return jsonify({"message": "Domain berhasil dihapus."}), 200


# --- Endpoint: redirect ---
@app.route("/<code>")
def redirect_to_url(code):
    # Deteksi apakah request berasal dari custom domain yang terdaftar
    custom_domain, domain_row = _get_request_domain()

    result = get_url_by_code(code, domain=custom_domain)

    if result is None:
        return render_template("404.html"), 404

    register_click(
        code,
        ip_address=request.remote_addr,
        user_agent=request.headers.get("User-Agent"),
        referrer=request.referrer,
        domain=custom_domain,
    )

    return redirect(result["original_url"], code=302)


if __name__ == "__main__":
    app.run(debug=True)
