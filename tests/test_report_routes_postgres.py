import os
import unittest
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import delete, text
from sqlmodel import Session, col

from app.core.security import create_access_token
from app.core.time_utils import now_wib
from app.db.session import engine
from app.main import app
from app.models.attendance import Attendance
from app.models.attendance_log import AttendanceLog
from app.models.location import Location
from app.models.user import User


@unittest.skipUnless(
    os.getenv("RUN_POSTGRES_INTEGRATION_TESTS") == "1",
    "Set RUN_POSTGRES_INTEGRATION_TESTS=1 to run against PostgreSQL.",
)
class ReportRoutesPostgresTests(unittest.TestCase):
    # Memastikan uji laporan menggunakan database PostgreSQL aplikasi.
    def setUp(self) -> None:
        if engine.dialect.name != "postgresql":
            self.fail("Uji integrasi laporan harus memakai PostgreSQL.")

        with engine.connect() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
        if database_name != "presensi_db":
            self.fail("Uji integrasi hanya diizinkan pada database presensi_db.")

        suffix = uuid.uuid4().hex[:12]
        self.employee_id = f"TEST-REPORT-{suffix}"
        self.admin_id: int | None = None
        self.user_id: int | None = None
        self.location_id: int | None = None
        self.access_token = create_access_token(
            {"sub": f"TEST-ADMIN-{suffix}", "role": "admin"}
        )
        self.report_date = now_wib().date()
        self.admin = User(
            employee_id=f"TEST-ADMIN-{suffix}",
            nama="Admin Integrasi Laporan",
            role="admin",
            password_hash="unused-integration-test-hash",
        )
        self.employee = User(
            employee_id=self.employee_id,
            nama="Karyawan Integrasi Laporan",
            role="karyawan",
            password_hash="unused-integration-test-hash",
        )
        self.location = Location(
            nama=f"Lokasi Uji Laporan {suffix}",
            latitude=-89.0,
            longitude=179.0,
            radius_meters=50,
            is_active=True,
        )
        self.addCleanup(engine.dispose)
        self.addCleanup(self.cleanup_test_records)

        with Session(engine) as session:
            session.add_all([self.admin, self.employee, self.location])
            session.commit()
            session.refresh(self.admin)
            session.refresh(self.employee)
            session.refresh(self.location)
            if (
                self.admin.id is None
                or self.employee.id is None
                or self.location.id is None
            ):
                self.fail("Fixture PostgreSQL tidak tersimpan.")
            self.admin_id = self.admin.id
            self.user_id = self.employee.id
            self.location_id = self.location.id
            session.add(
                Attendance(
                    user_id=self.employee.id,
                    location_id=self.location.id,
                    tanggal=self.report_date,
                    jam_masuk=now_wib(),
                    status="tepat_waktu",
                )
            )
            session.add(
                AttendanceLog(
                    user_id=self.employee.id,
                    aksi="masuk",
                    status="berhasil",
                    dibuat_pada=now_wib() + timedelta(seconds=5),
                    jarak_meter=3.0,
                    jarak_wajah=0.2,
                )
            )
            session.commit()

    # Menghapus hanya fixture yang dibuat oleh tes laporan ini.
    def cleanup_test_records(self) -> None:
        with Session(engine) as session:
            if self.user_id is not None:
                session.exec(
                    delete(AttendanceLog).where(
                        col(AttendanceLog.user_id) == self.user_id
                    )
                )
                session.exec(
                    delete(Attendance).where(
                        col(Attendance.user_id) == self.user_id
                    )
                )
                session.exec(delete(User).where(col(User.id) == self.user_id))
            if self.admin_id is not None:
                session.exec(
                    delete(User).where(col(User.id) == self.admin_id)
                )
            if self.location_id is not None:
                session.exec(
                    delete(Location).where(
                        col(Location.id) == self.location_id
                    )
                )
            session.commit()

    # Memverifikasi laporan harian dan log melalui HTTP ke PostgreSQL nyata.
    def test_admin_reports_return_postgres_records(self) -> None:
        if self.user_id is None:
            self.fail("Fixture PostgreSQL tidak tersimpan.")

        headers = {"Authorization": f"Bearer {self.access_token}"}
        with TestClient(app) as client:
            daily_response = client.get(
                f"/laporan/harian?tanggal={self.report_date.isoformat()}",
                headers=headers,
            )
            self.assertEqual(daily_response.status_code, 200)
            daily_report = daily_response.json()
            self.assertEqual(daily_report["total_karyawan"], len(daily_report["data"]))
            self.assertGreaterEqual(daily_report["hadir"], 1)
            employee_row = next(
                row
                for row in daily_report["data"]
                if row["employee_id"] == self.employee_id
            )
            self.assertEqual(employee_row["status"], "tepat_waktu")

            logs_response = client.get(
                "/laporan/log?hasil=berhasil&limit=500",
                headers=headers,
            )
            self.assertEqual(logs_response.status_code, 200)
            log_row = next(
                row
                for row in logs_response.json()
                if row["user_id"] == self.user_id
            )
            self.assertEqual(log_row["hasil"], "berhasil")
            self.assertNotIn("latitude", log_row)
            self.assertNotIn("longitude", log_row)

            summary_response = client.get(
                "/laporan/ringkasan-log",
                headers=headers,
            )
            self.assertEqual(summary_response.status_code, 200)
            self.assertGreaterEqual(
                summary_response.json().get("berhasil", 0),
                1,
            )

    # Menolak request laporan yang tidak menyertakan token admin.
    def test_reports_require_an_admin_token(self) -> None:
        with TestClient(app) as client:
            response = client.get("/laporan/harian")

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
