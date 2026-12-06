import json
import os
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import delete, text
from sqlmodel import Session, col, select

from app.core.security import create_access_token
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
class AttendanceRouterPostgresTests(unittest.TestCase):
    # Memastikan uji integrasi memakai PostgreSQL database aplikasi.
    def setUp(self) -> None:
        if engine.dialect.name != "postgresql":
            self.fail("Uji integrasi absensi harus memakai PostgreSQL.")

        with engine.connect() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
        if database_name != "presensi_db":
            self.fail("Uji integrasi hanya diizinkan pada database presensi_db.")

        self.employee_id = f"TEST-{uuid.uuid4().hex[:16]}"
        self.user_id: int | None = None
        self.location_id: int | None = None
        self.access_token = create_access_token(
            {"sub": self.employee_id, "role": "karyawan"}
        )
        self.location = Location(
            nama=f"Lokasi Uji {uuid.uuid4().hex[:8]}",
            latitude=-89.0,
            longitude=179.0,
            radius_meters=50,
            is_active=True,
        )
        self.user = User(
            employee_id=self.employee_id,
            nama="User Integrasi",
            role="karyawan",
            password_hash="unused-integration-test-hash",
            face_encodings=json.dumps([[0.1] * 128]),
        )
        with Session(engine) as session:
            session.add(self.location)
            session.add(self.user)
            session.commit()
            session.refresh(self.location)
            session.refresh(self.user)
            self.location_id = self.location.id
            self.user_id = self.user.id

        self.addCleanup(engine.dispose)
        self.addCleanup(self.cleanup_test_records)

    # Menghapus hanya data yang dibuat oleh tes ini dari PostgreSQL.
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
                session.exec(
                    delete(User).where(col(User.id) == self.user_id)
                )
            if self.location_id is not None:
                session.exec(
                    delete(Location).where(
                        col(Location.id) == self.location_id
                    )
                )
            session.commit()

    # Membentuk payload multipart check-in dengan koordinat dan file foto.
    def attendance_form(self, latitude: float, longitude: float):
        return {
            "data": {
                "latitude": str(latitude),
                "longitude": str(longitude),
            },
            "files": {
                "foto": ("face.jpg", b"test image bytes", "image/jpeg"),
            },
        }

    # Menguji semua endpoint attendance nyata, PostgreSQL, autentikasi dan audit log.
    def test_authenticated_attendance_endpoints_and_week_two_audit(self) -> None:
        if self.user_id is None or self.location_id is None:
            self.fail("Fixture PostgreSQL tidak tersimpan.")

        headers = {"Authorization": f"Bearer {self.access_token}"}
        with TestClient(app) as client:
            self.assertEqual(client.get("/absen/saya").status_code, 401)

            outside_form = self.attendance_form(0, 0)
            outside_response = client.post(
                "/absen/masuk",
                headers=headers,
                **outside_form,
            )
            self.assertEqual(outside_response.status_code, 400)
            self.assertIn("Di luar radius kantor", outside_response.json()["detail"])

            matched_form = self.attendance_form(-89, 179)
            with (
                patch(
                    "app.services.attendance_service.extract_face_encoding",
                    return_value=[0.1] * 128,
                ) as extract_encoding,
                patch(
                    "app.services.attendance_service.minimum_face_distance",
                    side_effect=[0.9, 0.1, 0.1],
                ) as compare_faces,
            ):
                mismatch_response = client.post(
                    "/absen/masuk",
                    headers=headers,
                    **matched_form,
                )
                self.assertEqual(mismatch_response.status_code, 400)
                self.assertEqual(
                    mismatch_response.json()["detail"],
                    "Wajah tidak cocok",
                )

                check_in_response = client.post(
                    "/absen/masuk",
                    headers=headers,
                    **matched_form,
                )
                self.assertEqual(check_in_response.status_code, 200)
                check_in_body = check_in_response.json()
                self.assertEqual(check_in_body["user_id"], self.user_id)
                self.assertEqual(check_in_body["jarak_masuk"], 0)
                self.assertIsNone(check_in_body["jarak_pulang"])
                self.assertNotIn("location_id", check_in_body)
                self.assertNotIn("face_encodings", check_in_body)
                self.assertNotIn("password_hash", check_in_body)

                duplicate_check_in = client.post(
                    "/absen/masuk",
                    headers=headers,
                    **matched_form,
                )
                self.assertEqual(duplicate_check_in.status_code, 400)
                self.assertEqual(
                    duplicate_check_in.json()["detail"],
                    "Sudah check-in hari ini",
                )

                check_out_response = client.post(
                    "/absen/pulang",
                    headers=headers,
                    **matched_form,
                )
                self.assertEqual(check_out_response.status_code, 200)
                check_out_body = check_out_response.json()
                self.assertIsNotNone(check_out_body["jam_pulang"])
                self.assertEqual(check_out_body["jarak_pulang"], 0)

                duplicate_check_out = client.post(
                    "/absen/pulang",
                    headers=headers,
                    **matched_form,
                )
                self.assertEqual(duplicate_check_out.status_code, 400)
                self.assertEqual(
                    duplicate_check_out.json()["detail"],
                    "Sudah check-out hari ini",
                )
                self.assertEqual(extract_encoding.call_count, 3)
                self.assertEqual(compare_faces.call_count, 3)

            history_response = client.get("/absen/saya", headers=headers)
            self.assertEqual(history_response.status_code, 200)
            history = history_response.json()
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["id"], check_in_body["id"])

            openapi = client.get("/openapi.json").json()
            routes = openapi["paths"]
            for path, method in (
                ("/absen/masuk", "post"),
                ("/absen/pulang", "post"),
                ("/absen/saya", "get"),
            ):
                self.assertIn("security", routes[path][method])
            multipart_schema_ref = routes["/absen/masuk"]["post"][
                "requestBody"
            ]["content"]["multipart/form-data"]["schema"]["$ref"]
            multipart_schema_name = multipart_schema_ref.rsplit("/", 1)[-1]
            self.assertEqual(
                set(
                    openapi["components"]["schemas"][multipart_schema_name][
                        "properties"
                    ]
                ),
                {"latitude", "longitude", "foto"},
            )

        with Session(engine) as session:
            attendance = session.exec(
                select(Attendance).where(
                    col(Attendance.user_id) == self.user_id
                )
            ).one()
            logs = session.exec(
                select(AttendanceLog)
                .where(col(AttendanceLog.user_id) == self.user_id)
                .order_by(col(AttendanceLog.id))
            ).all()

        self.assertEqual(attendance.jarak_masuk, 0)
        self.assertEqual(attendance.jarak_pulang, 0)
        self.assertEqual(
            [(log.aksi, log.status) for log in logs],
            [
                ("masuk", "ditolak_radius"),
                ("masuk", "ditolak_wajah"),
                ("masuk", "berhasil"),
                ("pulang", "berhasil"),
            ],
        )
        self.assertEqual(logs[1].jarak_wajah, 0.9)
        self.assertEqual(logs[2].jarak_wajah, 0.1)
        self.assertEqual(logs[3].jarak_wajah, 0.1)


if __name__ == "__main__":
    unittest.main()
