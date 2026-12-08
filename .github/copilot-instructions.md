# Instruksi Proyek & Asistensi AI — Backend Presensi (FastAPI + PostgreSQL)

## 1. Gambaran Umum Aplikasi

- **Nama Sistem:** REST API Presensi Berbasis Geofencing GPS dan Verifikasi Wajah.
- **Arsitektur Sistem:** Decoupled Backend (FastAPI + PostgreSQL) yang dikonsumsi oleh aplikasi mobile **Flutter** (absensi user) dan web dashboard **Vue.js 3** (manajemen admin).
- **Tujuan Utama:** Memvalidasi kehadiran user secara berurutan (Token JWT -> Cek duplikat absen hari ini -> Geofencing Haversine ke lokasi aktif terdekat -> Pencocokan encoding wajah 128-D terhadap data master -> Penentuan status `tepat_waktu`/`terlambat`), lalu menyimpan data absensi dan mencatat setiap percobaan (berhasil maupun gagal) ke tabel log untuk audit dan pengukuran akurasi (FRR/FAR).
- **Stack Teknologi:** Python 3.12, FastAPI, Uvicorn, PostgreSQL (`psycopg[binary]`), SQLModel / SQLAlchemy, Alembic, `pydantic-settings`, `PyJWT`, `bcrypt`, `face_recognition` (`dlib`), `Pillow`, `NumPy`.

## 2. Arsitektur Modular (Pemisahan Ketat 1 File = 1 Peran)

Gunakan pola pemisahan file ala Laravel agar mudah dipelajari pemula, namun tetap idiomatik FastAPI:

- `app/main.py`: Entry point FastAPI, konfigurasi CORS, dan pendaftaran router.
- `app/core/`:
  - `config.py`: Membaca variabel `.env` via `pydantic-settings`.
  - `security.py`: Hash/verifikasi `bcrypt`, buat/verifikasi JWT, dependency `get_current_user` dan `require_admin`.
  - `time_utils.py`: Waktu server zona **WIB (`Asia/Jakarta`)** dan tanggal hari ini.
- `app/db/`:
  - `session.py`: Engine PostgreSQL (`DATABASE_URL`) dan generator `get_session()`.
  - `base.py`: Kumpulan import seluruh model agar terbaca otomatis oleh Alembic.
  - `seed.py`: Seeding admin awal (`ADM001`) & pengaturan jam kerja default secara idempoten.
- `app/models/` _(Hanya tabel PostgreSQL `table=True`, 1 tabel per file)_:
  - `user.py`, `location.py`, `work_setting.py`, `attendance.py`, `attendance_log.py`.
- `app/schemas/` _(Hanya validasi input/output Pydantic, terpisah dari model DB)_:
  - `auth.py`, `user.py`, `location.py`, `work_setting.py`, `attendance.py`, `report.py`.
- `app/services/` _(Seluruh logika bisnis; router dilarang menulis rumus/query kompleks)_:
  - `auth_service.py`: Verifikasi kredensial & pembuatan token JWT.
  - `geofence_service.py`: Rumus Haversine & pengecekan radius ke kantor aktif terdekat.
  - `face_service.py`: Ekstraksi encoding wajah 128-D dari gambar & perbandingan jarak wajah (`FACE_THRESHOLD`).
  - `attendance_service.py`: Orkestrasi check-in (`/absen/masuk`) dan check-out (`/absen/pulang`).
  - `log_service.py`: Penyimpanan audit trail percobaan absensi (`berhasil`, `ditolak_radius`, `ditolak_wajah`, `ditolak_lain`).
  - `report_service.py`: Query dan pembentukan data laporan admin.
- `app/routers/` _(Hanya penerima HTTP request, penjaga auth/role, dan pemanggil service)_:
  - `auth_router.py`, `user_router.py`, `location_router.py`, `attendance_router.py`, `report_router.py`.

## 3. Peta Tahapan Pengerjaan Bertahap (Roadmap 3 Minggu)

Setiap kali user mengetik **"tahap selanjutnya"** (atau meminta lanjut), baca daftar status di `AI_LOG.md` lalu kerjakan **1 tahap saja** sesuai urutan berikut:

### Minggu 1 — Pondasi, PostgreSQL, & Master Data

- **Tahap 1.1:** `requirements.txt`, `.env.example`, `.gitignore`.
- **Tahap 1.2:** `app/core/config.py`, `app/core/time_utils.py`, `app/core/security.py`.
- **Tahap 1.3:** `app/db/session.py`, `app/models/user.py`, `app/models/location.py`, `app/models/work_setting.py`.
- **Tahap 1.4:** `app/models/attendance.py`, `app/models/attendance_log.py`, `app/db/base.py`.
- **Tahap 1.5:** Konfigurasi `alembic` (`alembic.ini` & `migrations/env.py`) + `app/db/seed.py`.
- **Tahap 1.6:** `app/schemas/auth.py`, `app/services/auth_service.py`, `app/routers/auth_router.py`.
- **Tahap 1.7:** `app/schemas/user.py`, `app/schemas/location.py`, `app/schemas/work_setting.py`.
- **Tahap 1.8:** `app/routers/user_router.py` (CRUD user saja dulu), `app/routers/location_router.py` (lokasi & pengaturan jam kerja), dan `app/main.py`.
- **Audit Minggu 1:** Cek pemisahan layer, migrasi PostgreSQL, Swagger `/docs`, dan keamanan skema output.

### Minggu 2 — Geofencing, Face Recognition, & Absensi

- **Tahap 2.1:** `app/services/geofence_service.py` + endpoint `POST /cek-lokasi` di `location_router.py`.
- **Tahap 2.2:** `app/services/face_service.py` + endpoint `POST /users/{id}/wajah` di `user_router.py`.
- **Tahap 2.3:** `app/services/log_service.py` & `app/schemas/attendance.py`.
- **Tahap 2.4:** `app/services/attendance_service.py` (alur lengkap check-in & check-out).
- **Tahap 2.5:** `app/routers/attendance_router.py` (`/absen/masuk`, `/absen/pulang`, `/absen/saya`) & daftarkan ke `app/main.py`.
- **Audit Minggu 2:** Uji skenario sukses & gagal (radius, wajah, double absen) dan verifikasi data di `attendance_logs`.

### Minggu 3 — Laporan Admin, Akurasi, & Finalisasi

- **Tahap 3.1:** `app/schemas/report.py` & `app/routers/report_router.py` (`/laporan/harian`, `/laporan/log`, `/laporan/ringkasan-log`) & daftarkan ke `app/main.py`.
- **Tahap 3.2:** Penyempurnaan error handling, validasi edge-case, dan dokumentasi `README.md`.
- **Audit Minggu 3:** Pengujian end-to-end seluruh endpoint & finalisasi `AI_LOG.md`.

## 4. Aturan Kerja & Hemat Token

- **Baca Status Sebelum Bertindak:** Sebelum menulis kode apa pun, periksa `AI_LOG.md` untuk mengetahui tahap terakhir yang selesai.
- **Satu Tahap per Giliran:** Kerjakan hanya file pada tahap aktif. Jangan melompat ke tahap berikutnya sebelum user memberi instruksi lanjut.
- **Edukasi Pemula:** Setelah selesai membuat/mengubah file, jelaskan secara ringkas alur kerja file tersebut (dari mana input datang, apa yang diproses, ke mana output dikirim) dan beri tahu perintah terminal jika perlu dijalankan (misal `alembic revision` atau `uvicorn`).
- **Penjelasan Fungsi:** Setiap function atau method yang dibuat/diubah wajib memiliki komentar singkat berbahasa Indonesia tepat di atas deklarasi fungsi. Jelaskan tujuan dan perilaku utamanya tanpa mengulang kode.
- **Standar Keamanan:** Jangan pernah mengembalikan `password_hash` atau `face_encodings` di response API; waktu selalu dari server WIB; identitas user absensi selalu dari JWT token.
- **Alur GitHub:** Jika repository lokal belum diinisialisasi, push awal boleh langsung ke `main` dengan remote `https://github.com/123ammar-sha/presensi-app-backend.git`:
  ```bash
  echo "# presensi-app-backend" >> README.md
  git init
  git add README.md
  git commit -m "first commit"
  git branch -M main
  git remote add origin https://github.com/123ammar-sha/presensi-app-backend.git
  git push -u origin main
  ```
  Jalankan setup awal hanya sekali dan pastikan `README.md` belum ada agar tidak menambahkan judul berulang. Setelah push awal ke `main`, gunakan branch kerja tetap `dev`; jika belum ada, buat dari `main` dengan `git switch -c dev` lalu push dengan `git push -u origin dev`. Sebelum memulai tahap berikutnya, pastikan berada di `dev` dan sinkronkan dengan `git pull origin dev`. Setelah setiap tahap selesai, periksa perubahan dan pastikan `.env`, kredensial, serta file rahasia tidak ikut di-stage, buat commit dengan pesan yang menyebut tahap, lalu push commit tersebut ke `dev`. Jangan bekerja atau push langsung ke `main`; merge `dev` ke `main` hanya setelah audit dan atas permintaan user.
- **Context7 MCP:** Gunakan MCP `context7` bila perlu memastikan sintaks terbaru FastAPI, SQLModel, atau Alembic.

## 5. Protokol Wajib Update `AI_LOG.md`

Setiap selesai mengerjakan satu tahap atau perubahan kode:

1. Centang `[x]` tahap yang baru selesai pada bagian **Checklist Progres Tahapan** di `AI_LOG.md`.
2. Tambahkan (_append_) entri baru di baris paling bawah `AI_LOG.md` dengan format:

---

### [YYYY-MM-DD HH:MM] - Tahap X.Y: <Judul Tahap>

- **Model AI:** <Nama model aktif>
- **Prompt User:** <Ringkasan prompt user>
- **File Dibuat:** <Daftar path file baru, atau "Tidak ada">
- **File Diubah:** <Daftar path file diubah, atau "Tidak ada">
- **Alur Kode:** <Penjelasan singkat cara kerja file agar mudah dipelajari>
- **Status Uji:** <Belum diuji / Teruji via Swagger / Siap audit>
