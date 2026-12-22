# Panduan Hosting API Presensi: Hugging Face Spaces + Supabase

Panduan ini menjalankan FastAPI pada Docker Space di Hugging Face dan
menggunakan PostgreSQL Supabase sebagai database. Langkahnya untuk deployment
uji/demo, bukan persetujuan untuk memindahkan data karyawan atau biometrik
produksi ke layanan cloud.

## Arsitektur

```text
Frontend
   |
   | HTTPS + Bearer token
   v
Hugging Face Docker Space (FastAPI)
   |
   | PostgreSQL TLS, session pooler
   v
Supabase PostgreSQL
```

Database lokal `presensi_db` sebelumnya telah dikosongkan. Panduan ini tidak
menyalin atau menghapus data lokal; database Supabase baru harus dimigrasikan
secara terpisah. Migrasi tidak berjalan otomatis saat aplikasi dimulai.

## Hal yang perlu disiapkan

- Akun Hugging Face dengan izin membuat dan menjalankan Docker Space.
- Akun Supabase dan sebuah project PostgreSQL.
- Git dan akses untuk push ke repository Space.
- Python 3.12 dan virtual environment proyek untuk menjalankan Alembic dari
  komputer lokal.

Hugging Face dapat mensyaratkan plan/kelayakan tertentu untuk menjalankan
Docker Space. Periksa pilihan hardware, harga, dan kuota yang tampil di akun
Anda sebelum membuat Space.

## 1. Buat project Supabase

1. Buat project Supabase baru untuk pengujian, atau pilih project kosong yang
   memang disediakan untuk aplikasi ini. Jangan memakai project produksi yang
   memiliki data lain.
2. Pilih region yang sesuai kebutuhan dan simpan database password di password
   manager. Password tidak perlu dikirim melalui chat atau disimpan di source
   code.
3. Setelah project siap, buka **Connect** di dashboard, pilih **Session
   pooler**, lalu salin connection string yang ditampilkan. Pooler session
   memakai IPv4 dan port `5432`; ini biasanya pilihan yang sesuai untuk host
   eksternal dengan jaringan IPv4.
4. Gunakan host, username, port, dan nama database persis dari dashboard.
   Jangan menebak hostname pooler.

Connection string Supabase biasanya berformat PostgreSQL biasa:

```text
postgresql://USERNAME:PASSWORD@POOLER_HOST:5432/postgres
```

Untuk aplikasi ini, gunakan driver psycopg dengan format:

```text
postgresql+psycopg://USERNAME:PASSWORD@POOLER_HOST:5432/postgres?sslmode=require
```

Contoh tersebut hanya format, bukan connection string siap pakai. Isi nilai
sesuai dashboard Supabase. Jika password mengandung karakter khusus seperti
`@`, `:`, `/`, `?`, `#`, atau spasi, lakukan URL-encoding pada password.
Connection string berisi kredensial database penuh—jangan masukkan ke chat,
Git, screenshot, atau frontend.

## 2. Siapkan skema dan admin di Supabase

Jalankan perintah berikut dari root repository. Proyek lokal sudah mempunyai
`.env` untuk konfigurasi lain; perintah `read -s` meminta connection string
Supabase secara tersembunyi dan hanya menggunakannya pada terminal saat ini.

Pertama, jalankan migrasi dan verifikasi database target:

```bash
read -rsp "Supabase DATABASE_URL: " DATABASE_URL
echo
export DATABASE_URL

./.venv/bin/alembic current
./.venv/bin/alembic upgrade head
./.venv/bin/alembic current
./.venv/bin/alembic check
```

Pastikan hostname pada connection string berasal dari project Supabase yang
benar sebelum migrasi. Revisi aplikasi saat panduan ini ditulis adalah
`337022cee804`; `alembic check` seharusnya melaporkan tidak ada operasi upgrade
baru. Jangan jalankan reset atau perintah `TRUNCATE` terhadap database Supabase.

Untuk membuat admin awal `ADM001` dan pengaturan kerja default pada database
Supabase, jalankan script berikut. Password diminta secara tersembunyi dan
tidak dicetak:

```bash
./.venv/bin/python - <<'PY'
from getpass import getpass

from sqlmodel import Session

from app.db.session import engine
from app.db.seed import seed_initial_data

password = getpass("Password baru admin ADM001: ")
confirmation = getpass("Ulangi password admin ADM001: ")
if password != confirmation:
    raise SystemExit("Password tidak cocok; data tidak di-seed.")

with Session(engine) as session:
    seed_initial_data(session, password)

print("Admin dan pengaturan kerja default berhasil dibuat.")
PY

unset DATABASE_URL
```

Jika Anda tidak ingin membuat akun sekarang, lewati script seed. Catat bahwa
login tidak dapat dilakukan sampai ada akun admin. Setelah migrasi, jika seed
dilewati, jalankan `unset DATABASE_URL` pada terminal yang sama untuk menghapus
connection string dari environment shell.

## 3. Siapkan metadata Docker Space

Buat Docker Space baru di Hugging Face:

1. Buka [huggingface.co/new-space](https://huggingface.co/new-space).
2. Pilih nama Space dan SDK **Docker**.
3. Untuk uji awal, pilih **Private**. Space private tidak dapat dipakai
   frontend publik; visibility dapat diubah kemudian setelah konsekuensinya
   dievaluasi.
4. Catat owner dan nama Space, misalnya `akunanda/presensi-api`.

Docker Space membutuhkan `README.md` di root repository dengan metadata Space
di bagian teratas. Tambahkan front matter berikut ke `README.md` yang sudah ada;
jangan mengganti isi dokumentasi lain:

```yaml
---
title: Presensi API
sdk: docker
app_port: 7860
---
```

Jika README memiliki front matter, gabungkan field `sdk` dan `app_port` ke blok
YAML tersebut—jangan membuat dua blok front matter.

## 4. Tambahkan Dockerfile

Buat `Dockerfile` pada root repository dengan isi berikut:

```dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        cmake \
        libopenblas-dev \
        liblapack-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt

RUN useradd --create-home --uid 1000 user
COPY --chown=user:user . /app

USER user
EXPOSE 7860

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
```

Dependensi `face_recognition` mengandalkan `dlib`, yang mungkin perlu dikompilasi
dari source. Karena itu build pertama dapat memakan waktu dan memerlukan
memori. Docker Space menjalankan container sebagai UID 1000; `COPY --chown`
memberikan akses baca ke source code. Database Supabase bersifat terpisah dan
tetap menyimpan data saat Space dibuat ulang.

Tambahkan `.dockerignore` agar konteks build tidak mengirim virtual environment,
file lokal, dan cache:

```text
.git
.venv
__pycache__
*.py[cod]
.env
.env.*
!.env.example
.pytest_cache
.mypy_cache
.pyright
.ruff_cache
tests
```

Periksa daftar sebelum push. Pastikan `.env`, backup database, file foto, token,
dan credential tidak ikut masuk ke repository atau Docker image.

## 5. Tambahkan Secrets ke Space

Di Space buka **Settings → Variables and secrets**. Tambahkan variabel berikut.
Nilai kredensial hanya dimasukkan di dashboard Hugging Face, bukan di file,
commit, log, atau chat.

| Nama | Jenis | Nilai |
|---|---|---|
| `DATABASE_URL` | Secret | Connection string Supabase Session pooler berformat `postgresql+psycopg://...` dan TLS `sslmode=require` |
| `SECRET_KEY` | Secret | Secret acak baru untuk deployment ini, berbeda dari development |
| `ALGORITHM` | Variable | `HS256` |
| `TOKEN_MENIT` | Variable | `30` |
| `FACE_THRESHOLD` | Variable | `0.6` |
| `TIMEZONE` | Variable | `Asia/Jakarta` |

Buat secret key di terminal lokal tanpa memasukkannya ke source code:

```bash
./.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Salin hasilnya langsung ke secret `SECRET_KEY` di dashboard. Jangan memakai
`SECRET_KEY` placeholder dari `.env.example`.

Untuk uji awal aplikasi dapat memakai database password Supabase di
`DATABASE_URL`. Untuk deployment lebih serius, hindari memakai role database
administrator sebagai kredensial runtime: siapkan role aplikasi dengan hak
minimum yang diperlukan, dan gunakan kredensial migrasi terpisah saat
menerapkan Alembic.

## 6. Push kode ke Hugging Face

Sebelum push, periksa repository:

```bash
git status --short
git check-ignore -v .env
```

Pastikan tidak ada secret atau file lokal di daftar yang akan dipush. Tambahkan
file satu per satu—hindari `git add .` jika ada perubahan lain yang belum
ditinjau. Setelah perubahan deploy siap dan Anda memang ingin mengirimkannya,
commit menggunakan workflow Git Anda.

Pasang Hugging Face CLI menggunakan installer resmi Linux, lalu login melalui
browser:

```bash
curl -LsSf https://hf.co/cli/install.sh | bash
hf auth login
```

Perintah login tidak perlu dijalankan di dalam source repository. Jangan pernah
menyimpan token Hugging Face di `.env`, Dockerfile, atau Git. Jika CLI
menawarkan untuk menyimpan kredensial Git, setujui hanya pada komputer pribadi
yang Anda percayai.

Tambahkan remote Space dan push branch yang sudah berisi file deploy:

```bash
git remote add hf https://huggingface.co/spaces/OWNER/NAMA_SPACE
git push hf HEAD:main
```

Ganti `OWNER/NAMA_SPACE` sesuai Space Anda. Jika remote `hf` sudah ada, periksa
dengan `git remote -v` sebelum mengubahnya; jangan menimpa remote tanpa
memastikan tujuannya. Setiap push dapat memulai build dan restart Space.

## 7. Periksa deployment

1. Buka tab **Logs** di Space dan tunggu Docker build serta aplikasi selesai
   start.
2. Buka halaman Space. Untuk Space yang bisa diakses oleh Anda, Swagger ada di
   `/docs` dan health check di `/`.
3. Base URL API adalah alamat HTTPS Space, tanpa tambahan `/api`. Contoh pola
   endpoint login:

   ```text
   https://OWNER-NAMA_SPACE.hf.space/auth/login
   ```

   Gunakan URL embed/domain yang ditampilkan Hugging Face untuk Space Anda;
   jangan menebak hostname jika formatnya berbeda.
4. Uji login dengan akun admin `ADM001` jika seed sudah dijalankan. Login
   memakai `application/x-www-form-urlencoded`, dengan field `username` dan
   `password`, bukan JSON.
5. Uji endpoint terproteksi menggunakan `Authorization: Bearer <access_token>`.
   Jika health check berhasil tetapi login gagal, cek koneksi `DATABASE_URL`
   dan logs Space.

Space private hanya dapat diakses owner dan collaborator. Untuk menghubungkan
frontend publik, Space perlu visibility yang memungkinkan runtime API diakses
oleh frontend; ubah visibility hanya setelah Anda mempertimbangkan bahwa API
bisa diakses dari internet. Pastikan autentikasi tetap diwajibkan pada
endpoint yang terlindungi.

## Pemecahan masalah

| Gejala | Kemungkinan dan pemeriksaan |
|---|---|
| Build gagal pada `dlib` | Periksa log compiler; kebutuhan kompilasi native dapat menambah waktu/memori build. Pastikan paket build pada Dockerfile tidak dihapus sebelum `pip install`. |
| Build sukses, aplikasi crash saat start | Pastikan metadata Space menyebut `sdk: docker`, `app_port: 7860`, dan command Uvicorn memakai port `7860`. |
| Health check berhasil, login/database gagal | Periksa nama secret `DATABASE_URL`, username/host/port pooler persis dari Supabase, password yang di-URL-encode, TLS, dan log aplikasi. Jangan mencetak connection string untuk debugging. |
| DNS atau koneksi Supabase timeout | Pilih Session pooler dari dashboard; direct connection dapat memerlukan IPv6 atau IPv4 add-on. |
| `alembic upgrade head` gagal | Jalankan dari root repository dan pastikan `DATABASE_URL` sementara menunjuk ke project Supabase uji, bukan database lain. |
| Space private menampilkan 404 dari frontend | Private Space tidak menyediakan app runtime untuk publik. Ubah visibility hanya jika memang ingin membuka akses dan telah meninjau keamanan. |
| Request browser ditolak CORS | Aplikasi saat ini mengizinkan semua origin untuk pengembangan. CORS bukan autentikasi; sebelum produksi, ubah konfigurasi aplikasi agar hanya origin frontend yang dipercaya diizinkan. |

## Keamanan dan batas penggunaan

- Database lokal sudah dikosongkan pada reset sebelumnya. Jangan menganggap
  data lokal sudah tersalin ke Supabase; lakukan migrasi/seed terpisah dan
  verifikasi target setiap kali.
- Aplikasi menyimpan encoding wajah, koordinat lokasi, dan riwayat absensi.
  Informasi biometrik dan lokasi bersifat sensitif. Gunakan data demo terlebih
  dahulu; jangan unggah data karyawan nyata sebelum kebijakan privasi, kontrol
  akses, retensi, backup, dan kewajiban hukum organisasi ditinjau.
- Jangan menaruh koneksi PostgreSQL atau `SECRET_KEY` pada frontend. Secret
  hanya berada pada Hugging Face Space Settings.
- Space dengan endpoint publik tetap menerima request internet. Gunakan
  password admin kuat dan rotasi secret bila pernah terekspos.
- Rate limit absensi saat ini disimpan dalam memori proses. Batas tersebut
  tidak global antar worker/restart.
- Docker Space disk lokal bersifat ephemeral. Jangan menyimpan foto atau data
  penting ke filesystem container; database tetap berada di Supabase.
- Quick Tunnel, jika sebelumnya dipakai untuk demo, tidak diperlukan setelah
  API tersedia di Space.

## Referensi resmi

- [Hugging Face Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker)
- [Hugging Face Spaces overview, visibility, hardware, secrets](https://huggingface.co/docs/hub/spaces-overview)
- [Hugging Face CLI](https://huggingface.co/docs/huggingface_hub/guides/cli)
- [Supabase: Connect to Postgres](https://supabase.com/docs/guides/database/connecting-to-postgres)
