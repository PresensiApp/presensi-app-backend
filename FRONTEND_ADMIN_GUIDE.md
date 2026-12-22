# Panduan Integrasi Frontend Admin Panel (Vue)

Dokumen ini adalah arahan khusus untuk pengembangan **Frontend Admin Panel** menggunakan **Vue** yang terhubung ke **Backend API Presensi (FastAPI)**.
Fokus dokumen ini hanya pada fitur **Admin Panel** (bukan fitur check-in/check-out karyawan).

---

## 1. Konfigurasi Dasar & Autentikasi

- **Base URL lokal:** `http://127.0.0.1:8000` (tidak ada prefix `/api`).
- **Dokumentasi interaktif:** `http://127.0.0.1:8000/docs` (Swagger UI) & `/openapi.json`.
- **CORS:** Saat ini backend mengizinkan semua origin (`*`) untuk pengembangan.

### Login (`POST /auth/login`)
Endpoint login menggunakan **OAuth2 form-urlencoded**, **bukan JSON**.

- **Content-Type:** `application/x-www-form-urlencoded`
- **Body:**
  - `username`: `employee_id` (contoh: `ADM001`)
  - `password`: password akun
- **Response (`200 OK`):**
  ```json
  {
    "access_token": "<jwt_token>",
    "token_type": "bearer"
  }
  ```

### Validasi Role Admin (`GET /saya`)
Setelah login, simpan `access_token` dan kirim di setiap request terlindungi:
```http
Authorization: Bearer <access_token>
```
Panggil `GET /saya` untuk mendapatkan profil user aktif:
```json
{
  "id": 1,
  "employee_id": "ADM001",
  "nama": "Admin",
  "jabatan": "Administrator",
  "role": "admin"
}
```
> **Aturan Frontend:** Pastikan hanya user dengan `role === "admin"` yang boleh masuk ke dashboard Admin Panel. Jika `role !== "admin"`, tampilkan pesan akses ditolak dan logout/redirect ke halaman login.

---

## 2. Manajemen Karyawan (`/users`)

Semua endpoint di bawah ini memerlukan token dengan `role: "admin"`.

| Method | Endpoint | Keterangan |
|---|---|---|
| `GET` | `/users?offset=0&limit=100` | Daftar user (`limit`: 1–100) |
| `POST` | `/users` | Tambah user baru |
| `GET` | `/users/{user_id}` | Detail user |
| `PATCH` | `/users/{user_id}` | Update profil / role / password |
| `DELETE` | `/users/{user_id}` | Hapus user (gagal `409` jika sudah punya data absensi) |
| `POST` | `/users/{user_id}/wajah` | Registrasi 1–3 foto wajah (`multipart/form-data`) |

### Validasi Form User
- `employee_id`: string, wajib, 1–50 karakter (unik).
- `nama`: string, wajib, 1–100 karakter.
- `jabatan`: string, opsional, maksimal 100 karakter.
- `role`: hanya `"admin"` atau `"karyawan"` (default `"karyawan"`).
- `password`: string, 6–72 karakter (wajib saat create, opsional saat edit/PATCH).

### Registrasi Wajah (`POST /users/{user_id}/wajah`)
- Gunakan `multipart/form-data` dengan field bernama `foto` (bisa 1 sampai 3 file gambar).
- Setiap foto harus memuat **tepat 1 wajah** yang jelas. Backend hanya menyimpan encoding wajah, bukan file foto asli.
- Response sukses: `{"jumlah_foto": <int>}`.

---

## 3. Manajemen Lokasi Kantor (`/locations`) & UX Map Picker

| Method | Endpoint | Keterangan |
|---|---|---|
| `GET` | `/locations` | Daftar semua lokasi kantor |
| `POST` | `/locations` | Tambah lokasi kantor baru |
| `GET` | `/locations/{location_id}` | Detail lokasi |
| `PATCH` | `/locations/{location_id}` | Update lokasi |
| `DELETE` | `/locations/{location_id}` | Hapus lokasi (gagal `409` jika sudah dipakai absensi) |

### Payload Lokasi (`POST` / `PATCH`)
```json
{
  "nama": "Kantor Pusat",
  "latitude": -6.200000,
  "longitude": 106.816666,
  "radius_meters": 100,
  "is_active": true
}
```
- `nama`: 1–100 karakter.
- `latitude`: `-90` sampai `90`.
- `longitude`: `-180` sampai `180`.
- `radius_meters`: integer `10` sampai `1000` (default `50`).
- `is_active`: boolean (default `true`).

### Arahan UX: Pemilihan Latitude & Longitude dengan Peta (Map Picker)
Agar pengalaman admin lebih nyaman dan minim kesalahan input koordinat manual:
1. **Tampilkan Peta Interaktif di Form Create/Edit Lokasi:**
   - Gunakan library peta seperti **Leaflet** (`leaflet` / `@vue-leaflet/vue-leaflet`) dengan tile **OpenStreetMap** (gratis, tanpa API key) atau Google Maps/Mapbox jika tersedia.
2. **Sinkronisasi Otomatis Peta ↔ Form:**
   - Saat admin **mengklik peta** atau **menggeser (drag) marker**, form input `latitude` dan `longitude` harus **otomatis terisi** dengan koordinat dari marker tersebut.
   - Sebaliknya, jika admin mengetik angka `latitude`/`longitude` secara manual di input, posisi marker di peta ikut berpindah.
3. **Visualisasi Radius Geofence:**
   - Gambar lingkaran (`L.circle`) di sekitar marker sesuai nilai `radius_meters` pada form. Saat slider/input `radius_meters` diubah (10–1000 m), ukuran lingkaran di peta langsung berubah secara real-time.
4. **Fitur Tambahan yang Disarankan:**
   - Tombol **"Gunakan Lokasi Saya Saat Ini"** (memanfaatkan `navigator.geolocation`) untuk memusatkan peta dengan cepat saat testing/setup.

---

## 4. Pengaturan Jam Kerja (`/work-settings`)

| Method | Endpoint | Keterangan |
|---|---|---|
| `GET` | `/work-settings` | Ambil pengaturan jam kerja aktif |
| `PATCH` | `/work-settings` | Ubah jam masuk, toleransi, atau jam pulang |

### Format & Validasi
```json
{
  "jam_masuk": "08:00:00",
  "toleransi_menit": 15,
  "jam_pulang": "17:00:00"
}
```
- `jam_masuk` & `jam_pulang`: format waktu `HH:MM:SS` (atau `HH:MM`), **tidak boleh menyertakan zona waktu/offset** (misal jangan kirim `08:00:00Z` atau `08:00:00+07:00`, karena backend menangani waktu sebagai WIB).
- `toleransi_menit`: integer `0` sampai `120`.

---

## 5. Laporan & Audit Log (`/laporan/*`)

| Method | Endpoint | Query Params | Keterangan |
|---|---|---|---|
| `GET` | `/laporan/harian` | `tanggal` (opsional, `YYYY-MM-DD`) | Rekap harian semua karyawan |
| `GET` | `/laporan/log` | `hasil` (opsional), `limit` (1–500, default 100) | Log percobaan absensi |
| `GET` | `/laporan/ringkasan-log` | - | Jumlah total log per kategori `hasil` |

### Detail Nilai & Status
- **Status di `/laporan/harian`:** `"tepat_waktu"`, `"terlambat"`, `"belum_absen"`.
- **Filter `hasil` di `/laporan/log`:** `"berhasil"`, `"ditolak_radius"`, `"ditolak_wajah"`, `"ditolak_lain"`.
- Catatan: Response `/laporan/log` sengaja tidak mengembalikan koordinat GPS mentah.

---

## 6. Penanganan Error HTTP

Tangani status HTTP berikut secara konsisten di interceptor HTTP (misalnya Axios/Fetch):
- `400`: Pelanggaran aturan bisnis / alur tidak valid.
- `401`: Token tidak ada, tidak valid, atau kedaluwarsa → redirect ke halaman login & hapus token.
- `403`: Role bukan `admin` → tampilkan pesan akses ditolak.
- `404`: Data tidak ditemukan.
- `409`: Konflik data (contoh: `employee_id` sudah terdaftar, atau user/lokasi tidak bisa dihapus karena sudah memiliki riwayat absensi).
- `422`: Validasi input gagal (tampilkan detail error per field dari response FastAPI).
