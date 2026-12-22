# Panduan Menjalankan API Presensi melalui Cloudflare Tunnel

Panduan ini menjelaskan cara menjalankan backend Presensi di komputer lokal,
lalu mengaksesnya dari internet melalui **Cloudflare Quick Tunnel**. Quick
Tunnel cocok untuk demo dan pengujian sementara, bukan deployment produksi.

## Gambaran alur

```text
Frontend / perangkat lain
          |
          | HTTPS ke URL acak *.trycloudflare.com
          v
Cloudflare Quick Tunnel (cloudflared)
          |
          | HTTP ke 127.0.0.1:8000
          v
FastAPI + PostgreSQL di komputer lokal
```

Cloudflare menyediakan URL HTTPS publik yang diteruskan ke server lokal.
PostgreSQL tetap berada di komputer lokal; tunnel hanya meneruskan request HTTP
ke API.

## 1. Persiapan

Langkah berikut menggunakan Ubuntu/Debian dan dijalankan dari root repository.
Pastikan Python 3.12, PostgreSQL, koneksi internet, dan repository aplikasi
tersedia.

### Paket sistem untuk pemrosesan wajah

```bash
sudo apt update
sudo apt install -y python3.12 python3.12-venv build-essential cmake \
  libopenblas-dev liblapack-dev postgresql postgresql-contrib
```

Jika PostgreSQL sudah terpasang, pastikan servicenya aktif:

```bash
sudo systemctl enable --now postgresql
```

Paket build dibutuhkan jika dependensi `dlib` tidak tersedia sebagai wheel pada
mesin Anda.

### Virtual environment dan dependensi Python

```bash
python3.12 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt
```

Proyek menggunakan `setuptools<81` karena dependensi model wajah memerlukan
`pkg_resources`.

## 2. Siapkan PostgreSQL

Jika database dan role aplikasi belum ada, buat role dengan password yang
diminta secara interaktif, lalu buat database:

```bash
sudo -u postgres createuser --pwprompt presensi_user
sudo -u postgres createdb --owner=presensi_user presensi_db
```

Jika Anda sudah memiliki database atau memakai role PostgreSQL yang berbeda,
gunakan nilai yang sesuai pada konfigurasi di bawah; jangan membuat database
duplikat.

## 3. Konfigurasi aplikasi

Buat file konfigurasi lokal:

```bash
cp .env.example .env
```

Buat secret key acak:

```bash
./.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Edit `.env` dan sesuaikan setidaknya `DATABASE_URL` serta `SECRET_KEY`:

```dotenv
DATABASE_URL=postgresql+psycopg://presensi_user:PASSWORD_DATABASE@localhost:5432/presensi_db
SECRET_KEY=GANTI_DENGAN_SECRET_KEY_ACAK
ALGORITHM=HS256
TOKEN_MENIT=30
FACE_THRESHOLD=0.6
TIMEZONE=Asia/Jakarta
```

Ganti `PASSWORD_DATABASE` dengan password role PostgreSQL tadi dan masukkan
secret key yang dihasilkan. Jika password database mengandung karakter khusus
seperti `@`, `:`, `/`, atau `#`, lakukan URL-encoding pada password di
`DATABASE_URL`. Jangan membagikan atau meng-commit `.env`.

## 4. Jalankan migrasi dan siapkan admin

Migrasi tidak dijalankan otomatis saat aplikasi dimulai. Terapkan skema:

```bash
./.venv/bin/alembic upgrade head
./.venv/bin/alembic current
```

Buat akun admin awal `ADM001` dan pengaturan kerja default. Password admin
akan diminta tanpa ditampilkan:

```bash
./.venv/bin/python - <<'PY'
from getpass import getpass

from sqlmodel import Session

from app.db.session import engine
from app.db.seed import seed_initial_data

password = getpass("Password admin awal: ")
with Session(engine) as session:
    seed_initial_data(session, password)
print("Seed admin dan pengaturan kerja selesai.")
PY
```

Seed aman dijalankan ulang untuk admin `ADM001` dan pengaturan kerja default.
Catat password admin dengan aman karena password dibutuhkan untuk login.

## 5. Jalankan API lokal

Buka terminal pertama di root repository:

```bash
./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Biarkan proses ini tetap berjalan. Pastikan API merespons dari komputer lokal
dengan terminal kedua:

```bash
curl http://127.0.0.1:8000/
```

Response yang diharapkan:

```json
{"message":"API Presensi aktif"}
```

Alamat lokal:

- API: `http://127.0.0.1:8000`
- Swagger: `http://127.0.0.1:8000/docs`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`

API tidak memakai prefix `/api`.

## 6. Pasang Cloudflare Tunnel

Untuk Ubuntu/Debian 64-bit (amd64), unduh paket resmi Cloudflare dan pasang:

```bash
curl -L \
  https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb \
  -o /tmp/cloudflared-linux-amd64.deb
sudo apt install /tmp/cloudflared-linux-amd64.deb
cloudflared --version
```

Jika arsitektur komputer Anda bukan amd64, pilih paket yang sesuai dari
[halaman unduhan resmi cloudflared](https://developers.cloudflare.com/tunnel/downloads/).

## 7. Buka Quick Tunnel

Buka terminal kedua (atau terminal baru) dan jalankan:

```bash
cloudflared tunnel --url http://127.0.0.1:8000
```

Quick Tunnel tidak memerlukan akun Cloudflare atau domain. Tunggu sampai
terminal menampilkan alamat seperti:

```text
https://random-words.trycloudflare.com
```

Jangan tutup terminal tunnel. Uji URL tersebut di terminal ketiga dengan
mengganti alamat contoh:

```bash
curl https://random-words.trycloudflare.com/
```

Swagger dapat dibuka melalui:

```text
https://random-words.trycloudflare.com/docs
```

URL HTTPS tersebut adalah **Base URL API** untuk frontend, tanpa akhiran `/api`.
Contoh URL endpoint login:

```text
https://random-words.trycloudflare.com/auth/login
```

URL Quick Tunnel bersifat sementara dan berubah saat tunnel dibuat ulang.
Jika frontend menyimpan Base URL di konfigurasi, perbarui nilainya setiap kali
hostname baru diterbitkan.

## 8. Menguji autentikasi API

Login menggunakan employee ID dan password admin yang sudah di-seed. Ganti URL
dan password placeholder:

```bash
curl -X POST https://random-words.trycloudflare.com/auth/login \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'username=ADM001' \
  --data-urlencode 'password=PASSWORD_ADMIN'
```

Response berisi `access_token`. Gunakan token tersebut untuk endpoint yang
memerlukan login:

```text
Authorization: Bearer <access_token>
```

Contoh pengujian profil:

```bash
curl https://random-words.trycloudflare.com/saya \
  -H 'Authorization: Bearer <access_token>'
```

Login menerima form `application/x-www-form-urlencoded`, bukan JSON. Endpoint
absensi menerima `multipart/form-data` dengan field `latitude`, `longitude`,
dan file `foto`. Check-in (`POST /absen/masuk`) dan check-out
(`POST /absen/pulang`) dibatasi satu request per detik per pengguna untuk
masing-masing endpoint; request terlalu cepat mendapat HTTP 429.

## 9. Menghentikan aplikasi

Tekan `Ctrl+C` pada terminal `cloudflared` untuk menutup tunnel dan membuat
URL-nya tidak dapat digunakan lagi. Tekan `Ctrl+C` pada terminal Uvicorn untuk
menghentikan API.

## Pemecahan masalah

| Masalah | Pemeriksaan |
|---|---|
| `curl http://127.0.0.1:8000/` gagal | Pastikan Uvicorn berjalan dan port yang dipakai sesuai. |
| API gagal terhubung ke PostgreSQL | Periksa service PostgreSQL, database/role, dan `DATABASE_URL` di `.env`. |
| `alembic upgrade head` gagal | Pastikan dependensi terpasang dan `DATABASE_URL` valid. |
| URL `trycloudflare.com` tidak merespons | Pastikan API lokal tetap aktif dan proses `cloudflared` masih berjalan; tunnel meneruskan ke `127.0.0.1:8000`. |
| Login menghasilkan 401 | Periksa employee ID dan password admin; format request harus form-urlencoded. |
| Browser frontend gagal memanggil API | Pastikan Base URL memakai hostname tunnel terbaru dan cek pesan CORS di console browser. |
| Foto ditolak atau gagal diproses | Pastikan upload mengirim field `foto` dan gambar memenuhi aturan deteksi wajah aplikasi. |

## Peringatan keamanan

- Quick Tunnel membuat API lokal dapat diakses dari internet oleh siapa pun yang
  mengetahui URL. Perlakukan URL tersebut sebagai informasi yang perlu
  dibagikan dengan hati-hati; URL acak bukan mekanisme autentikasi.
- Gunakan hanya untuk pengembangan/demo dengan data uji. Jangan gunakan data
  karyawan nyata, password produksi, atau database produksi melalui Quick
  Tunnel.
- Autentikasi API tetap berlaku untuk endpoint terlindungi, tetapi endpoint
  publik seperti health check dan login tetap dapat diakses dari internet.
- Aplikasi saat ini memakai CORS `allow_origins=["*"]` untuk pengembangan.
  CORS bukan kontrol akses; batasi origin sebelum penggunaan yang lebih luas.
- Server di atas dijalankan dengan `--reload` untuk pengembangan. Jangan
  menjalankan konfigurasi tersebut sebagai layanan produksi.
- Quick Tunnel tidak menjamin ketersediaan, dan hostname berubah setiap kali
  tunnel dibuat ulang. Untuk penggunaan permanen, siapkan Cloudflare Tunnel
  bernama dengan domain dan kebijakan akses yang sesuai.

## Referensi resmi

- [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
- [Unduh cloudflared](https://developers.cloudflare.com/tunnel/downloads/)
