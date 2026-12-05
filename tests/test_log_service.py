import unittest
from unittest.mock import patch

from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models.attendance_log import AttendanceLog
from app.models.user import User
from app.services.log_service import record_attendance_log


class LogServiceTests(unittest.TestCase):
    # Menyiapkan database SQLite sementara untuk membuktikan commit log mandiri.
    def setUp(self) -> None:
        self.engine: Engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)

    # Menyimpan detail percobaan, termasuk jarak GPS dan jarak wajah.
    def test_record_attendance_log_persists_all_attempt_metrics(self) -> None:
        with Session(self.engine) as session:
            user = User(
                employee_id="EMP001",
                nama="Karyawan",
                role="karyawan",
                password_hash="not-used-in-this-test",
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            user_id = user.id

        with patch("app.services.log_service.engine", self.engine):
            record_attendance_log(
                user_id=user_id,
                jenis="masuk",
                hasil="ditolak_wajah",
                latitude=-6.2,
                longitude=106.8,
                jarak_meter=24.5,
                jarak_wajah=0.42,
                keterangan="Wajah tidak cocok",
            )

        with Session(self.engine) as session:
            log = session.exec(select(AttendanceLog)).one()

        self.assertEqual(log.user_id, user_id)
        self.assertEqual(log.aksi, "masuk")
        self.assertEqual(log.status, "ditolak_wajah")
        self.assertEqual(log.jarak_meter, 24.5)
        self.assertEqual(log.jarak_wajah, 0.42)
        self.assertEqual(log.keterangan, "Wajah tidak cocok")
        self.assertIsNotNone(log.dibuat_pada)
