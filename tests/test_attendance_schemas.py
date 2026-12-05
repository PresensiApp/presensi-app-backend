import unittest
from datetime import date, datetime

from app.models.attendance import Attendance
from app.models.attendance_log import AttendanceLog
from app.schemas.attendance import AttendanceLogResponse, AttendanceResponse


class AttendanceSchemaTests(unittest.TestCase):
    # Memetakan model absensi internal ke field response kontrak lama.
    def test_attendance_response_preserves_public_fields(self) -> None:
        attendance = Attendance(
            id=5,
            user_id=12,
            location_id=3,
            tanggal=date(2026, 12, 5),
            jam_masuk=datetime(2026, 12, 5, 8, 0),
            status="tepat_waktu",
            jarak_meter=22.5,
            jarak_masuk=22.5,
            jarak_pulang=14.2,
        )

        response = AttendanceResponse.model_validate(attendance)

        self.assertEqual(
            set(response.model_dump()),
            {
                "id",
                "user_id",
                "tanggal",
                "jam_masuk",
                "jam_pulang",
                "status",
                "jarak_masuk",
                "jarak_pulang",
            },
        )
        self.assertEqual(response.jarak_masuk, 22.5)
        self.assertEqual(response.jarak_pulang, 14.2)

    # Memetakan nama kolom audit internal ke nama field API yang lama.
    def test_attendance_log_response_uses_legacy_field_names(self) -> None:
        log = AttendanceLog(
            id=9,
            user_id=12,
            aksi="masuk",
            status="ditolak_wajah",
            keterangan="Wajah tidak cocok",
            jarak_meter=22.5,
            jarak_wajah=0.41,
        )

        response = AttendanceLogResponse.model_validate(log)

        self.assertEqual(response.jenis, "masuk")
        self.assertEqual(response.hasil, "ditolak_wajah")
        self.assertEqual(response.jarak_wajah, 0.41)
        self.assertEqual(
            set(response.model_dump()),
            {
                "id",
                "user_id",
                "waktu",
                "jenis",
                "hasil",
                "jarak_meter",
                "jarak_wajah",
                "keterangan",
            },
        )
