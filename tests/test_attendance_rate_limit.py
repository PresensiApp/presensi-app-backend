import unittest
from io import BytesIO
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.security import get_current_user
from app.db.session import get_session
from app.main import app
from app.models.user import User


class AttendanceRateLimitTests(unittest.TestCase):
    # Menyiapkan database sementara dan pengguna untuk request attendance.
    def setUp(self) -> None:
        self.engine: Engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(self.engine)
        self.session = Session(self.engine)
        self.previous_overrides = app.dependency_overrides.copy()
        self.user = User(
            employee_id="EMP001",
            nama="Karyawan Uji",
            role="karyawan",
            password_hash="test-hash",
        )
        self.other_user = User(
            employee_id="EMP002",
            nama="Karyawan Uji 2",
            role="karyawan",
            password_hash="test-hash",
        )
        self.session.add_all([self.user, self.other_user])
        self.session.commit()
        app.dependency_overrides[get_session] = lambda: self.session
        self._current_identity = {"sub": "EMP001", "role": "karyawan"}
        app.dependency_overrides[get_current_user] = (
            lambda: self._current_identity
        )
        self.client = TestClient(app)
        self.addCleanup(self._restore_test_resources)

    # Memulihkan dependency aplikasi dan menutup sumber daya database uji.
    def _restore_test_resources(self) -> None:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)
        self.session.close()
        self.engine.dispose()

    # Membentuk multipart absensi dengan koordinat dan file foto uji.
    def _attendance_form(self) -> dict[str, object]:
        return {
            "data": {"latitude": "-6.2", "longitude": "106.8"},
            "files": {"foto": ("photo.jpg", BytesIO(b"test"), "image/jpeg")},
        }

    # Menolak request berulang pada route yang sama dan memberi Retry-After.
    def test_repeated_check_in_is_throttled_before_service_call(self) -> None:
        with (
            patch(
                "app.core.rate_limit._last_requests",
                {},
            ),
            patch(
                "app.core.rate_limit.monotonic",
                side_effect=[100.0, 100.2],
            ),
            patch(
                "app.routers.attendance_router.perform_check_in",
                side_effect=HTTPException(
                    status_code=400,
                    detail="Simulasi validasi bisnis",
                ),
            ) as perform_check_in,
        ):
            first_response = self.client.post(
                "/absen/masuk",
                **self._attendance_form(),
            )
            limited_response = self.client.post(
                "/absen/masuk",
                **self._attendance_form(),
            )

        self.assertEqual(first_response.status_code, 400)
        self.assertEqual(limited_response.status_code, 429)
        self.assertEqual(limited_response.headers["retry-after"], "1")
        self.assertEqual(perform_check_in.call_count, 1)

    # Memastikan cooldown terpisah per route dan per pengguna.
    def test_cooldown_is_scoped_to_user_and_attendance_route(self) -> None:
        with (
            patch(
                "app.core.rate_limit._last_requests",
                {},
            ),
            patch(
                "app.core.rate_limit.monotonic",
                side_effect=[200.0, 200.1, 200.2, 200.3],
            ),
            patch(
                "app.routers.attendance_router.perform_check_in",
                side_effect=HTTPException(400, "Simulasi"),
            ) as perform_check_in,
            patch(
                "app.routers.attendance_router.perform_check_out",
                side_effect=HTTPException(400, "Simulasi"),
            ) as perform_check_out,
        ):
            first_check_in = self.client.post(
                "/absen/masuk",
                **self._attendance_form(),
            )
            limited_check_in = self.client.post(
                "/absen/masuk",
                **self._attendance_form(),
            )
            first_check_out = self.client.post(
                "/absen/pulang",
                **self._attendance_form(),
            )

            self._current_identity = {
                "sub": "EMP002",
                "role": "karyawan",
            }
            other_user_check_in = self.client.post(
                "/absen/masuk",
                **self._attendance_form(),
            )

        self.assertEqual(first_check_in.status_code, 400)
        self.assertEqual(limited_check_in.status_code, 429)
        self.assertEqual(first_check_out.status_code, 400)
        self.assertEqual(other_user_check_in.status_code, 400)
        self.assertEqual(perform_check_in.call_count, 2)
        self.assertEqual(perform_check_out.call_count, 1)

    # Mengizinkan request baru tepat setelah cooldown berakhir.
    def test_check_in_is_allowed_after_one_second_cooldown(self) -> None:
        with (
            patch(
                "app.core.rate_limit._last_requests",
                {},
            ),
            patch(
                "app.core.rate_limit.monotonic",
                side_effect=[300.0, 300.999, 301.0],
            ),
            patch(
                "app.routers.attendance_router.perform_check_in",
                side_effect=HTTPException(
                    status_code=400,
                    detail="Simulasi validasi bisnis",
                ),
            ) as perform_check_in,
        ):
            first_response = self.client.post(
                "/absen/masuk",
                **self._attendance_form(),
            )
            limited_response = self.client.post(
                "/absen/masuk",
                **self._attendance_form(),
            )
            after_cooldown_response = self.client.post(
                "/absen/masuk",
                **self._attendance_form(),
            )

        self.assertEqual(first_response.status_code, 400)
        self.assertEqual(limited_response.status_code, 429)
        self.assertEqual(after_cooldown_response.status_code, 400)
        self.assertEqual(perform_check_in.call_count, 2)


if __name__ == "__main__":
    unittest.main()
