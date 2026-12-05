import json
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.models.attendance import Attendance
from app.models.location import Location
from app.models.user import User
from app.models.work_setting import PengaturanKerja
from app.services.attendance_service import check_in, check_out


class AttendanceServiceTests(unittest.TestCase):
    # Menyiapkan database SQLite dan data user/lokasi untuk tiap skenario.
    def setUp(self) -> None:
        self.engine: Engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(self.engine)
        self.session = Session(self.engine)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.session.close)

        self.user = User(
            employee_id="EMP001",
            nama="Karyawan",
            role="karyawan",
            password_hash="not-used-in-this-test",
            face_encodings=json.dumps([[0.1] * 128]),
        )
        self.location = Location(
            nama="Kantor Pusat",
            latitude=-6.2,
            longitude=106.8,
            radius_meters=100,
            is_active=True,
        )
        self.session.add_all([self.user, self.location, PengaturanKerja(id=1)])
        self.session.commit()
        self.session.refresh(self.user)
        self.session.refresh(self.location)

    # Memastikan data fixture memiliki ID foreign key setelah disimpan.
    def persisted_ids(self) -> tuple[int, int]:
        if self.user.id is None or self.location.id is None:
            self.fail("User dan lokasi seharusnya sudah tersimpan.")
        return self.user.id, self.location.id

    # Mengembalikan timestamp WIB tetap supaya aturan jadwal dapat diuji.
    def current_time(self, hour: int = 8, minute: int = 15) -> datetime:
        return datetime(
            2026,
            12,
            5,
            hour,
            minute,
            tzinfo=ZoneInfo("Asia/Jakarta"),
        )

    # Menjalankan check-in sukses dan mengembalikan mock catatan audit.
    def run_successful_check_in(
        self,
        current_time: datetime,
    ) -> tuple[Attendance, MagicMock]:
        with (
            patch(
                "app.services.attendance_service.now_wib",
                return_value=current_time,
            ),
            patch(
                "app.services.attendance_service.extract_face_encoding",
                return_value=[0.1] * 128,
            ),
            patch(
                "app.services.attendance_service.minimum_face_distance",
                return_value=0.1,
            ),
            patch(
                "app.services.attendance_service.record_attendance_log"
            ) as record_log,
        ):
            result = check_in(
                self.session,
                self.user,
                -6.2,
                106.8,
                b"image",
            )
        return result, record_log

    # Menyimpan check-in dengan jarak, lokasi, dan status tepat waktu.
    def test_check_in_saves_attendance_and_success_log(self) -> None:
        attendance, record_log = self.run_successful_check_in(self.current_time())

        self.assertEqual(attendance.user_id, self.user.id)
        self.assertEqual(attendance.location_id, self.location.id)
        self.assertEqual(attendance.status, "tepat_waktu")
        self.assertEqual(attendance.jarak_meter, 0)
        self.assertEqual(attendance.jarak_masuk, 0)
        self.assertEqual(
            attendance.jam_masuk.replace(tzinfo=ZoneInfo("Asia/Jakarta")),
            self.current_time(),
        )
        record_log.assert_called_once()
        self.assertEqual(record_log.call_args.args[:3], (self.user.id, "masuk", "berhasil"))
        self.assertEqual(record_log.call_args.kwargs["jarak_wajah"], 0.1)

    # Menandai keterlambatan setelah jam masuk ditambah masa toleransi.
    def test_check_in_marks_late_after_tolerance(self) -> None:
        attendance, _ = self.run_successful_check_in(
            self.current_time(minute=16)
        )

        self.assertEqual(attendance.status, "terlambat")

    # Menolak check-in duplikat sebelum geofence atau ekstraksi wajah.
    def test_check_in_rejects_duplicate_for_same_day(self) -> None:
        user_id, location_id = self.persisted_ids()
        existing_attendance = Attendance(
            user_id=user_id,
            location_id=location_id,
            tanggal=self.current_time().date(),
            jam_masuk=self.current_time(),
            status="tepat_waktu",
        )
        self.session.add(existing_attendance)
        self.session.commit()

        with (
            patch(
                "app.services.attendance_service.now_wib",
                return_value=self.current_time(),
            ),
            patch(
                "app.services.attendance_service.extract_face_encoding"
            ) as extract_faces,
            patch(
                "app.services.attendance_service.record_attendance_log"
            ) as record_log,
        ):
            with self.assertRaises(HTTPException) as raised:
                check_in(self.session, self.user, -6.2, 106.8, b"image")

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(raised.exception.detail, "Sudah check-in hari ini")
        extract_faces.assert_not_called()
        record_log.assert_not_called()

    # Menolak lokasi di luar radius dan mencatat percobaan sebelum wajah diproses.
    def test_check_in_rejects_outside_radius_and_logs_attempt(self) -> None:
        with (
            patch(
                "app.services.attendance_service.now_wib",
                return_value=self.current_time(),
            ),
            patch(
                "app.services.attendance_service.extract_face_encoding"
            ) as extract_faces,
            patch(
                "app.services.attendance_service.record_attendance_log"
            ) as record_log,
        ):
            with self.assertRaises(HTTPException) as raised:
                check_in(self.session, self.user, 0, 0, b"image")

        self.assertEqual(raised.exception.status_code, 400)
        self.assertIn("Di luar radius kantor", raised.exception.detail)
        record_log.assert_called_once()
        self.assertEqual(
            record_log.call_args.args[:3],
            (self.user.id, "masuk", "ditolak_radius"),
        )
        extract_faces.assert_not_called()

    # Menolak absensi saat user belum mendaftarkan encoding wajah.
    def test_check_in_rejects_user_without_registered_face(self) -> None:
        self.user.face_encodings = None
        self.session.add(self.user)
        self.session.commit()

        with (
            patch(
                "app.services.attendance_service.now_wib",
                return_value=self.current_time(),
            ),
            patch(
                "app.services.attendance_service.record_attendance_log"
            ) as record_log,
        ):
            with self.assertRaises(HTTPException) as raised:
                check_in(self.session, self.user, -6.2, 106.8, b"image")

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(
            record_log.call_args.args[:3],
            (self.user.id, "masuk", "ditolak_lain"),
        )

    # Menolak wajah yang jarak encoding-nya melebihi ambang konfigurasi.
    def test_check_in_rejects_face_mismatch_and_logs_distance(self) -> None:
        with (
            patch(
                "app.services.attendance_service.now_wib",
                return_value=self.current_time(),
            ),
            patch(
                "app.services.attendance_service.extract_face_encoding",
                return_value=[0.9] * 128,
            ),
            patch(
                "app.services.attendance_service.minimum_face_distance",
                return_value=2.0,
            ),
            patch(
                "app.services.attendance_service.record_attendance_log"
            ) as record_log,
        ):
            with self.assertRaises(HTTPException) as raised:
                check_in(self.session, self.user, -6.2, 106.8, b"image")

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(raised.exception.detail, "Wajah tidak cocok")
        self.assertEqual(
            record_log.call_args.args[:3],
            (self.user.id, "masuk", "ditolak_wajah"),
        )
        self.assertEqual(record_log.call_args.kwargs["jarak_wajah"], 2.0)

    # Mencatat kondisi master encoding rusak tanpa menyamarkannya sebagai penolakan user.
    def test_check_in_reports_corrupt_master_encoding_as_server_error(self) -> None:
        with (
            patch(
                "app.services.attendance_service.now_wib",
                return_value=self.current_time(),
            ),
            patch(
                "app.services.attendance_service.extract_face_encoding",
                return_value=[0.1] * 128,
            ),
            patch(
                "app.services.attendance_service.minimum_face_distance",
                side_effect=RuntimeError("invalid master encoding"),
            ),
            patch(
                "app.services.attendance_service.record_attendance_log"
            ) as record_log,
        ):
            with self.assertRaises(HTTPException) as raised:
                check_in(self.session, self.user, -6.2, 106.8, b"image")

        self.assertEqual(raised.exception.status_code, 500)
        self.assertEqual(
            record_log.call_args.args[:3],
            (self.user.id, "masuk", "ditolak_lain"),
        )
        self.assertEqual(
            record_log.call_args.kwargs["keterangan"],
            "Data encoding wajah master tidak valid",
        )

    # Mencatat kegagalan ekstraksi foto dan meneruskan HTTP error aslinya.
    def test_check_in_logs_invalid_face_image(self) -> None:
        image_error = HTTPException(status_code=400, detail="File bukan gambar yang valid")
        with (
            patch(
                "app.services.attendance_service.now_wib",
                return_value=self.current_time(),
            ),
            patch(
                "app.services.attendance_service.extract_face_encoding",
                side_effect=image_error,
            ),
            patch(
                "app.services.attendance_service.record_attendance_log"
            ) as record_log,
        ):
            with self.assertRaises(HTTPException) as raised:
                check_in(self.session, self.user, -6.2, 106.8, b"invalid")

        self.assertIs(raised.exception, image_error)
        self.assertEqual(
            record_log.call_args.args[:3],
            (self.user.id, "masuk", "ditolak_wajah"),
        )

    # Menolak check-out jika user belum memiliki check-in hari ini.
    def test_check_out_rejects_missing_check_in(self) -> None:
        with patch(
            "app.services.attendance_service.now_wib",
            return_value=self.current_time(),
        ):
            with self.assertRaises(HTTPException) as raised:
                check_out(self.session, self.user, -6.2, 106.8, b"image")

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(raised.exception.detail, "Belum check-in hari ini")

    # Menolak check-out kedua tanpa melakukan verifikasi wajah lagi.
    def test_check_out_rejects_duplicate(self) -> None:
        user_id, location_id = self.persisted_ids()
        attendance = Attendance(
            user_id=user_id,
            location_id=location_id,
            tanggal=self.current_time().date(),
            jam_masuk=self.current_time(),
            jam_pulang=self.current_time(hour=17),
            status="tepat_waktu",
        )
        self.session.add(attendance)
        self.session.commit()

        with (
            patch(
                "app.services.attendance_service.now_wib",
                return_value=self.current_time(hour=18),
            ),
            patch(
                "app.services.attendance_service.extract_face_encoding"
            ) as extract_faces,
        ):
            with self.assertRaises(HTTPException) as raised:
                check_out(self.session, self.user, -6.2, 106.8, b"image")

        self.assertEqual(raised.exception.detail, "Sudah check-out hari ini")
        extract_faces.assert_not_called()

    # Menyimpan waktu dan jarak check-out setelah lokasi dan wajah tervalidasi.
    def test_check_out_updates_attendance_and_success_log(self) -> None:
        user_id, location_id = self.persisted_ids()
        attendance = Attendance(
            user_id=user_id,
            location_id=location_id,
            tanggal=self.current_time().date(),
            jam_masuk=self.current_time(),
            status="tepat_waktu",
            jarak_masuk=12.4,
        )
        self.session.add(attendance)
        self.session.commit()

        with (
            patch(
                "app.services.attendance_service.now_wib",
                return_value=self.current_time(hour=17),
            ),
            patch(
                "app.services.attendance_service.extract_face_encoding",
                return_value=[0.1] * 128,
            ),
            patch(
                "app.services.attendance_service.minimum_face_distance",
                return_value=0.12,
            ),
            patch(
                "app.services.attendance_service.record_attendance_log"
            ) as record_log,
        ):
            result = check_out(
                self.session,
                self.user,
                -6.2,
                106.8,
                b"image",
            )

        if result.jam_pulang is None:
            self.fail("Waktu check-out seharusnya tersimpan.")
        self.assertEqual(
            result.jam_pulang.replace(tzinfo=ZoneInfo("Asia/Jakarta")),
            self.current_time(hour=17),
        )
        self.assertEqual(result.jarak_masuk, 12.4)
        self.assertEqual(result.jarak_pulang, 0)
        self.assertEqual(record_log.call_args.args[:3], (self.user.id, "pulang", "berhasil"))
        self.assertEqual(record_log.call_args.kwargs["jarak_wajah"], 0.12)

    # Menolak update kondisional jika check-out sudah berubah sebelum commit.
    def test_check_out_rejects_race_after_initial_duplicate_check(self) -> None:
        user_id, location_id = self.persisted_ids()
        attendance = Attendance(
            user_id=user_id,
            location_id=location_id,
            tanggal=self.current_time().date(),
            jam_masuk=self.current_time(),
            status="tepat_waktu",
        )
        self.session.add(attendance)
        self.session.commit()

        # Mensimulasikan request lain yang menyelesaikan checkout lebih dahulu.
        def simulate_other_checkout(*args: object):
            self.assertEqual(len(args), 6)
            attendance.jam_pulang = self.current_time(hour=17)
            self.session.add(attendance)
            return self.location, 0.0, 0.12

        with (
            patch(
                "app.services.attendance_service.now_wib",
                return_value=self.current_time(hour=17),
            ),
            patch(
                "app.services.attendance_service._verify_attendance_attempt",
                side_effect=simulate_other_checkout,
            ),
            patch(
                "app.services.attendance_service.record_attendance_log"
            ) as record_log,
        ):
            with self.assertRaises(HTTPException) as raised:
                check_out(self.session, self.user, -6.2, 106.8, b"image")

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(raised.exception.detail, "Sudah check-out hari ini")
        record_log.assert_not_called()


if __name__ == "__main__":
    unittest.main()
