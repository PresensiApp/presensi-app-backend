# Backend Aplikasi Presensi

REST API presensi karyawan dengan FastAPI dan PostgreSQL. API menangani
autentikasi JWT, pengelolaan karyawan dan lokasi, geofencing, verifikasi
wajah, check-in/check-out, audit log, dan laporan admin.

## Teknologi

- Python 3.12
- FastAPI dan Uvicorn
- PostgreSQL, SQLModel, SQLAlchemy, dan Alembic
- JWT dan bcrypt
- `face_recognition`, dlib, Pillow, dan NumPy

## Persiapan

### Dependensi sistem untuk pemrosesan wajah

Pada Ubuntu/Debian, pasang paket build jika dlib belum tersedia sebagai
wheel pada mesin Anda:

```bash
sudo apt update
sudo apt install build-essential cmake libopenblas-dev liblapack-dev
```

### Virtual environment dan paket Python

Jalankan dari root repository:

```bash
python3.12 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt
```

Proyek mengunci `setuptools<81` karena dependensi model wajah menggunakan
`pkg_resources`.

### PostgreSQL dan konfigurasi lokal

Pastikan PostgreSQL berjalan dan database `presensi_db` sudah dibuat. Salin
contoh konfigurasi:

```bash
cp .env.example .env
```

Edit `.env` dan isi `DATABASE_URL` dengan username/password PostgreSQL Anda.
Ganti juga `SECRET_KEY` dengan nilai acak yang hanya disimpan secara lokal.
Contoh membuat kunci:

```bash
./.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Jangan commit `.env` atau membagikan secret key. Variabel yang dibaca aplikasi:

| Variabel         | Kegunaan                                            |
| ---------------- | --------------------------------------------------- |
| `DATABASE_URL`   | URL koneksi `postgresql+psycopg://...`              |
| `SECRET_KEY`     | Kunci penandatangan JWT                             |
| `ALGORITHM`      | Algoritma JWT, biasanya `HS256`                     |
| `TOKEN_MENIT`    | Masa berlaku token                                  |
| `FACE_THRESHOLD` | Batas jarak encoding untuk kecocokan wajah          |
| `TIMEZONE`       | Zona waktu server; gunakan `Asia/Jakarta` untuk WIB |

## Migrasi dan data awal

Migrasi tidak dijalankan otomatis saat aplikasi mulai. Setelah `.env` siap:

```bash
./.venv/bin/alembic upgrade head
./.venv/bin/alembic current
```

Untuk membuat admin awal `ADM001` dan pengaturan kerja default, jalankan
perintah berikut. Password diminta secara tersembunyi, tidak ditulis ke
command history:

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

Fungsi seed idempoten untuk `ADM001` dan pengaturan kerja ID 1. Simpan
password admin dengan aman; jangan memasukkannya ke source code.

## Menjalankan aplikasi

```bash
./.venv/bin/uvicorn app.main:app --reload
```

- Base URL lokal: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`
- Health check: `GET http://127.0.0.1:8000/`

Tidak ada prefix `/api`. Jika port 8000 sudah digunakan, hentikan server lama
atau jalankan Uvicorn dengan port lain, misalnya `--port 8001`.

Untuk mengakses dari perangkat fisik di jaringan lokal, jalankan dengan
`--host 0.0.0.0` lalu gunakan alamat IP komputer tersebut. Android Emulator
umumnya mengakses host komputer melalui `http://10.0.2.2:8000`.

## Autentikasi

Login menerima form OAuth2, bukan JSON:

```text
POST /auth/login
username=<employee_id>
password=<password>
```

Contoh:

```bash
curl -X POST http://127.0.0.1:8000/auth/login \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'username=ADM001' \
  --data-urlencode 'password=<password>'
```

Gunakan `access_token` yang diterima sebagai header pada endpoint terlindungi:

```text
Authorization: Bearer <access_token>
```

`GET /saya` mengembalikan profil akun dari token aktif. `GET /absen/saya`
mengembalikan riwayat absensi akun tersebut.

## Endpoint API

`{user_id}` dan `{location_id}` adalah ID integer database. Endpoint bertanda
**Admin** memerlukan bearer token dengan role `admin`; endpoint **Login**
memerlukan bearer token pengguna yang valid.

| Method   | Path                        | Akses  | Keterangan                                                     |
| -------- | --------------------------- | ------ | -------------------------------------------------------------- |
| `GET`    | `/`                         | Publik | Health check ringan                                            |
| `POST`   | `/auth/login`               | Publik | Login menggunakan form `username` (employee ID) dan `password` |
| `GET`    | `/saya`                     | Login  | Profil pengguna aktif                                          |
| `GET`    | `/users?offset=0&limit=100` | Admin  | Daftar pengguna; limit 1–100                                   |
| `POST`   | `/users`                    | Admin  | Membuat pengguna                                               |
| `GET`    | `/users/{user_id}`          | Admin  | Detail pengguna                                                |
| `PATCH`  | `/users/{user_id}`          | Admin  | Memperbarui profil atau password                               |
| `DELETE` | `/users/{user_id}`          | Admin  | Menghapus pengguna jika tidak direferensikan transaksi         |
| `POST`   | `/users/{user_id}/wajah`    | Admin  | Mendaftarkan 1–3 foto pada field multipart `foto`              |
| `GET`    | `/locations`                | Admin  | Daftar lokasi kantor                                           |
| `POST`   | `/locations`                | Admin  | Membuat lokasi kantor                                          |
| `GET`    | `/locations/{location_id}`  | Admin  | Detail lokasi                                                  |
| `PATCH`  | `/locations/{location_id}`  | Admin  | Memperbarui lokasi                                             |
| `DELETE` | `/locations/{location_id}`  | Admin  | Menghapus lokasi yang tidak dipakai absensi                    |
| `GET`    | `/work-settings`            | Admin  | Membaca jadwal kerja                                           |
| `PATCH`  | `/work-settings`            | Admin  | Mengubah jam masuk/pulang dan toleransi                        |
| `POST`   | `/cek-lokasi`               | Login  | Memeriksa lokasi aktif terdekat                                |
| `POST`   | `/absen/masuk`              | Login  | Check-in dengan koordinat dan foto                             |
| `POST`   | `/absen/pulang`             | Login  | Check-out dengan koordinat dan foto                            |
| `GET`    | `/absen/saya`               | Login  | Riwayat absensi sendiri                                        |
| `GET`    | `/laporan/harian`           | Admin  | Rekap semua karyawan, termasuk `belum_absen`                   |
| `GET`    | `/laporan/log`              | Admin  | Log percobaan; filter `hasil`, limit 1–500                     |
| `GET`    | `/laporan/ringkasan-log`    | Admin  | Jumlah log per hasil                                           |

### Contoh payload JSON

Membuat pengguna:

```json
{
  "employee_id": "EMP001",
  "nama": "Nama Karyawan",
  "jabatan": "Staf",
  "role": "karyawan",
  "password": "<password>"
}
```

Membuat lokasi:

```json
{
  "nama": "Kantor Pusat",
  "latitude": -6.2,
  "longitude": 106.8,
  "radius_meters": 100,
  "is_active": true
}
```

Mengecek lokasi menggunakan JSON `{"latitude": -6.2, "longitude": 106.8}`.

Untuk check-in/check-out, kirim `multipart/form-data` berisi field `latitude`,
`longitude`, dan satu file `foto`. Foto harus memuat tepat satu wajah yang
dapat dideteksi dan dicocokkan dengan encoding wajah terdaftar.

Endpoint `POST /absen/masuk` dan `POST /absen/pulang` membatasi setiap pengguna
hingga satu request per detik untuk masing-masing endpoint. Request yang terlalu
cepat mendapat HTTP `429 Too Many Requests` dengan header `Retry-After`.
Pembatasan ini tidak berlaku untuk riwayat `GET /absen/saya`.

### Parameter laporan

- `GET /laporan/harian?tanggal=2026-12-10`: tanggal opsional; default adalah
  tanggal WIB dari server.
- `GET /laporan/log?hasil=ditolak_radius&limit=50`: `hasil` opsional dan
  dibatasi ke `berhasil`, `ditolak_radius`, `ditolak_wajah`, atau
  `ditolak_lain`; `limit` default 100, rentang 1–500.

Response user tidak mengandung `password_hash` atau `face_encodings`.
Response laporan log tidak mengeluarkan koordinat GPS mentah.

## Aturan bisnis utama

- Identitas pengguna absensi ditentukan dari JWT, bukan dari body request.
- Waktu dan tanggal absensi bersumber dari server dengan zona waktu `WIB`.
- Lokasi dipilih dari kantor aktif terdekat dan divalidasi terhadap radiusnya.
- Setiap pengguna hanya memiliki satu check-in harian; check-out harus
  mengikuti check-in dan hanya dapat dilakukan sekali.
- Status masuk adalah `tepat_waktu` atau `terlambat`, berdasarkan jadwal dan
  toleransi yang tersimpan.
- Log menyimpan percobaan yang berhasil maupun yang ditolak.
- Encoding wajah disimpan; foto asli tidak disimpan.

Status HTTP umum: `400` untuk pelanggaran alur/validasi bisnis, `401` untuk
autentikasi gagal, `403` untuk role yang tidak berhak, `404` untuk data tidak
ada, `409` untuk konflik, `422` untuk input yang tidak valid, dan `429` untuk
request absensi yang terlalu cepat.

## Pengujian dan audit

Jalankan seluruh unit dan integration tests:

```bash
./.venv/bin/python -m unittest discover -s tests -v
```

Tes integrasi PostgreSQL sengaja dinonaktifkan secara default. Untuk
menjalankannya, pastikan `.env` menunjuk ke database PostgreSQL `presensi_db`
yang sudah dimigrasikan, lalu jalankan:

```bash
RUN_POSTGRES_INTEGRATION_TESTS=1 ./.venv/bin/python -m unittest discover -s tests -v
```

Tes terintegrasi membuat fixture ber-ID unik dan menghapus fixture itu
sesudahnya. Jangan arahkan tes ke database produksi. Uji integrasi absensi
memock ekstraksi dan pencocokan wajah; uji ini memverifikasi HTTP, autentikasi,
aturan layanan, serta persistence PostgreSQL, bukan akurasi foto nyata.

Pemeriksaan tambahan:

```bash
./.venv/bin/alembic current
./.venv/bin/alembic check
./.venv/bin/python -m pip check
./.venv/bin/python -m compileall -q app tests
```

## Catatan deployment

Konfigurasi CORS aplikasi saat ini mengizinkan semua origin untuk kemudahan
pengembangan. Sebelum deployment, batasi `allow_origins` ke domain frontend
yang dipercaya. Gunakan HTTPS, secret key yang kuat, database terkelola dengan
akses terbatas, dan jangan menjalankan server produksi dengan `--reload`.
Pastikan kapasitas/ukuran unggahan foto dan kebijakan penyimpanan log sesuai
kebutuhan deployment.
Rate limit absensi saat ini disimpan di memori proses. Jika aplikasi dijalankan
dengan beberapa worker atau replica, gunakan penyimpanan bersama seperti Redis
atau rate limiting di API gateway agar batas berlaku global. State limiter
direset saat proses aplikasi dimulai ulang.

---

title: Presensi API
sdk: docker
app_port: 7860

---
