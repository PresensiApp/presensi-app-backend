import unittest
from datetime import date, datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.security import get_current_user
from app.db.session import get_session
from app.main import app
from app.models.attendance import Attendance
from app.models.attendance_log import AttendanceLog
from app.models.location import Location
from app.models.user import User


class ReportRouteTests(unittest.TestCase):
    # Menyiapkan database sementara berisi karyawan dan data laporan.
    def setUp(self) -> None:
        self.engine: Engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(self.engine)
        self.session = Session(self.engine)
        self.previous_overrides = app.dependency_overrides.copy()
        app.dependency_overrides[get_session] = lambda: self.session
        self.client = TestClient(app)

        self.admin = self.create_user("ADM001", "admin")
        self.employee = self.create_user("EMP001", "karyawan")
        self.create_user("EMP002", "karyawan")
        self.location = Location(
            nama="Kantor Pusat",
            latitude=-6.2,
            longitude=106.8,
            radius_meters=100,
        )
        self.session.add(self.location)
        self.session.commit()
        self.session.refresh(self.location)

        user_id = self.employee.id
        location_id = self.location.id
        if user_id is None or location_id is None:
            self.fail("User dan lokasi seharusnya sudah tersimpan.")

        self.session.add(
            Attendance(
                user_id=user_id,
                location_id=location_id,
                tanggal=date(2026, 12, 8),
                jam_masuk=datetime(
                    2026, 12, 8, 8, 0, tzinfo=ZoneInfo("Asia/Jakarta")
                ),
                status="tepat_waktu",
            )
        )
        self.session.add_all(
            [
                AttendanceLog(
                    user_id=user_id,
                    aksi="masuk",
                    status="berhasil",
                    dibuat_pada=datetime(
                        2026, 12, 8, 8, 0, tzinfo=ZoneInfo("Asia/Jakarta")
                    ),
                    latitude=-6.2,
                    longitude=106.8,
                    jarak_meter=3.0,
                    jarak_wajah=0.2,
                ),
                AttendanceLog(
                    user_id=user_id,
                    aksi="pulang",
                    status="ditolak_radius",
                    dibuat_pada=datetime(
                        2026, 12, 8, 17, 0, tzinfo=ZoneInfo("Asia/Jakarta")
                    ),
                    keterangan="Di luar radius",
                ),
                AttendanceLog(
                    user_id=None,
                    aksi="masuk",
                    status="ditolak_lain",
                    dibuat_pada=datetime(
                        2026, 12, 8, 7, 0, tzinfo=ZoneInfo("Asia/Jakarta")
                    ),
                ),
            ]
        )
        self.session.commit()
        self.addCleanup(self._restore_test_resources)

    # Menambah akun fixture dengan role yang diminta.
    def create_user(self, employee_id: str, role: str) -> User:
        user = User(
            employee_id=employee_id,
            nama=employee_id,
            role=role,
            password_hash="test-hash",
        )
        self.session.add(user)
        self.session.commit()
        self.session.refresh(user)
        return user

    # Memulihkan dependency aplikasi dan menutup sumber daya database uji.
    def _restore_test_resources(self) -> None:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)
        self.session.close()
        self.engine.dispose()

    # Mengembalikan semua karyawan, termasuk yang belum absen pada tanggalnya.
    def test_daily_report_includes_absent_employees_and_legacy_shape(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "ADM001",
            "role": "admin",
        }

        response = self.client.get("/laporan/harian?tanggal=2026-12-08")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "tanggal": "2026-12-08",
                "total_karyawan": 2,
                "hadir": 1,
                "data": [
                    {
                        "employee_id": "EMP001",
                        "nama": "EMP001",
                        "status": "tepat_waktu",
                        "jam_masuk": "2026-12-08T08:00:00",
                        "jam_pulang": None,
                    },
                    {
                        "employee_id": "EMP002",
                        "nama": "EMP002",
                        "status": "belum_absen",
                        "jam_masuk": None,
                        "jam_pulang": None,
                    },
                ],
            },
        )

    # Menggunakan tanggal WIB hari ini bila query tanggal tidak diberikan.
    def test_daily_report_defaults_to_server_wib_date(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "ADM001",
            "role": "admin",
        }
        with patch(
            "app.routers.report_router.today_wib",
            return_value=date(2026, 12, 8),
        ):
            response = self.client.get("/laporan/harian")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["tanggal"], "2026-12-08")

    # Memfilter log hasil tertentu dan menyaring field internal lokasi.
    def test_log_report_filters_and_returns_legacy_response_fields(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "ADM001",
            "role": "admin",
        }

        response = self.client.get(
            "/laporan/log?hasil=berhasil&limit=1"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        reported_log = response.json()[0]
        self.assertIsInstance(reported_log["id"], int)
        self.assertEqual(
            {key: value for key, value in reported_log.items() if key != "id"},
            {
                "user_id": self.employee.id,
                "waktu": "2026-12-08T08:00:00",
                "jenis": "masuk",
                "hasil": "berhasil",
                "jarak_meter": 3.0,
                "jarak_wajah": 0.2,
                "keterangan": None,
            },
        )

    # Tetap menyajikan log sistem yang tidak terhubung ke akun pengguna.
    def test_log_report_allows_missing_user(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "ADM001",
            "role": "admin",
        }

        response = self.client.get("/laporan/log?hasil=ditolak_lain")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertIsNone(response.json()[0]["user_id"])

    # Menolak nilai limit yang nol atau melewati batas server.
    def test_log_report_validates_limit_and_filter(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "ADM001",
            "role": "admin",
        }

        for query in (
            "limit=0",
            "limit=501",
            "hasil=unknown",
        ):
            with self.subTest(query=query):
                response = self.client.get(f"/laporan/log?{query}")
                self.assertEqual(response.status_code, 422)

    # Menangani tanggal kalender tidak valid dan tanggal tanpa absensi.
    def test_daily_report_handles_invalid_and_empty_dates(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "ADM001",
            "role": "admin",
        }

        invalid_response = self.client.get(
            "/laporan/harian?tanggal=2026-02-30"
        )
        self.assertEqual(invalid_response.status_code, 422)

        empty_date_response = self.client.get(
            "/laporan/harian?tanggal=2026-12-09"
        )
        self.assertEqual(empty_date_response.status_code, 200)
        self.assertEqual(empty_date_response.json()["hadir"], 0)
        self.assertTrue(
            all(
                row["status"] == "belum_absen"
                for row in empty_date_response.json()["data"]
            )
        )

    # Mengembalikan array kosong bila filter log yang valid tidak memiliki hasil.
    def test_log_report_returns_empty_list_for_no_matching_rows(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "ADM001",
            "role": "admin",
        }

        response = self.client.get("/laporan/log?hasil=ditolak_wajah")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    # Mengembalikan ringkasan kosong saat belum ada catatan log.
    def test_log_summary_returns_empty_object_without_logs(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "ADM001",
            "role": "admin",
        }
        for log in self.session.exec(select(AttendanceLog)).all():
            self.session.delete(log)
        self.session.commit()

        response = self.client.get("/laporan/ringkasan-log")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {})

    # Mengelompokkan semua hasil log dan jumlahnya.
    def test_log_summary_returns_counts_grouped_by_status(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "ADM001",
            "role": "admin",
        }

        response = self.client.get("/laporan/ringkasan-log")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "berhasil": 1,
                "ditolak_radius": 1,
                "ditolak_lain": 1,
            },
        )

    # Memastikan seluruh laporan dibatasi untuk admin dan menolak anonim.
    def test_report_routes_require_admin(self) -> None:
        self.assertEqual(
            self.client.get("/laporan/harian").status_code,
            401,
        )
        self.assertEqual(
            self.client.get(
                "/laporan/harian",
                headers={"Authorization": "Bearer malformed-token"},
            ).status_code,
            401,
        )
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "EMP001",
            "role": "karyawan",
        }
        self.assertEqual(
            self.client.get("/laporan/harian").status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main()
