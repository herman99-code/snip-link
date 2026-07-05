-- Schema untuk Supabase (Postgres).
-- Jalankan ini di Supabase Dashboard > SQL Editor.

create table if not exists users (
    id bigint generated always as identity primary key,
    name text not null,
    email text not null unique,
    password_hash text not null,
    role text not null default 'free',        -- 'free' | 'premium'
    premium_until timestamptz,
    created_at timestamptz not null default now()
);

create table if not exists urls (
    id bigint generated always as identity primary key,
    user_id bigint not null references users(id) on delete cascade,
    original_url text not null,
    short_code text not null unique,
    is_custom_alias boolean not null default false,
    clicks integer not null default 0,
    custom_domain text default null,          -- domain kustom (null = pakai domain sniplink)
    created_at timestamptz not null default now()
);

create index if not exists idx_urls_user_id on urls(user_id);
create index if not exists idx_urls_custom_domain on urls(custom_domain);

create table if not exists click_logs (
    id bigint generated always as identity primary key,
    url_id bigint not null references urls(id) on delete cascade,
    ip_address text,
    user_agent text,
    referrer text,
    clicked_at timestamptz not null default now()
);

create index if not exists idx_click_logs_url_id on click_logs(url_id);

create table if not exists payments (
    id bigint generated always as identity primary key,
    user_id bigint not null references users(id) on delete cascade,
    order_id text not null unique,
    amount integer not null,
    snap_token text,
    status text not null default 'pending',   -- 'pending' | 'success' | 'failed'
    payment_type text,
    paid_at timestamptz,
    created_at timestamptz not null default now()
);

create index if not exists idx_payments_user_id on payments(user_id);

-- Tabel custom domain untuk user premium
-- Jalankan ALTER ini jika tabel urls sudah ada sebelumnya:
-- ALTER TABLE urls ADD COLUMN IF NOT EXISTS custom_domain text DEFAULT NULL;
create table if not exists custom_domains (
    id bigint generated always as identity primary key,
    user_id bigint not null references users(id) on delete cascade,
    domain text not null unique,              -- e.g. "go.mybrand.com"
    verify_token text not null,               -- token untuk TXT record DNS
    is_verified boolean not null default false,
    created_at timestamptz not null default now()
);

create index if not exists idx_custom_domains_user_id on custom_domains(user_id);
create index if not exists idx_custom_domains_domain on custom_domains(domain);

-- Catatan: karena backend Flask ini mengakses tabel lewat SERVICE ROLE KEY
-- (bypass Row Level Security), kamu TIDAK perlu menulis RLS policy supaya
-- fitur di atas berfungsi. Kalau nanti ada kebutuhan akses langsung dari
-- frontend/browser dengan anon key, baru saat itu tambahkan RLS policy.
alter table users enable row level security;
alter table urls enable row level security;
alter table click_logs enable row level security;
alter table payments enable row level security;
alter table custom_domains enable row level security;

-- 1. Tambah kolom custom_domain di tabel urls jika belum ada
ALTER TABLE urls ADD COLUMN IF NOT EXISTS custom_domain text DEFAULT NULL;

-- 2. Buat index untuk custom_domain
CREATE INDEX IF NOT EXISTS idx_urls_custom_domain ON urls(custom_domain);

-- 3. Tambah tabel baru custom_domains
CREATE TABLE IF NOT EXISTS custom_domains (
    id bigint generated always as identity primary key,
    user_id bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    domain text NOT NULL UNIQUE,        -- e.g. "go.mybrand.com"
    verify_token text NOT NULL,         -- token untuk TXT record DNS
    is_verified boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- 4. Buat index untuk custom_domains
CREATE INDEX IF NOT EXISTS idx_custom_domains_user_id ON custom_domains(user_id);
CREATE INDEX IF NOT EXISTS idx_custom_domains_domain ON custom_domains(domain);

-- 5. Aktifkan Row Level Security (RLS)
ALTER TABLE custom_domains ENABLE ROW LEVEL SECURITY;
