import unittest

from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.security import get_current_user
from app.db.session import get_session
from app.main import app
from app.models.user import User


class UserProfileRouteTests(unittest.TestCase):
    # Menyiapkan database sementara dan mengalihkan sesi route ke SQLite.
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
        self.user = User(
            employee_id="EMP001",
            nama="Karyawan Uji",
            jabatan="Analis",
            role="karyawan",
            password_hash="secret-hash",
            face_encodings="[[0.1, 0.2]]",
        )
        self.session.add(self.user)
        self.session.commit()
        self.session.refresh(self.user)
        self.addCleanup(self._restore_test_resources)

    # Memulihkan dependency aplikasi dan menutup sumber daya database uji.
    def _restore_test_resources(self) -> None:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)
        self.session.close()
        self.engine.dispose()

    # Mengembalikan profil publik milik identitas JWT tanpa data rahasia.
    def test_saya_returns_authenticated_user_profile(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "EMP001",
            "role": "karyawan",
        }

        response = self.client.get("/saya")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "id": self.user.id,
                "employee_id": "EMP001",
                "nama": "Karyawan Uji",
                "jabatan": "Analis",
                "role": "karyawan",
            },
        )
        self.assertNotIn("password_hash", response.json())
        self.assertNotIn("face_encodings", response.json())

    # Menolak request profil tanpa bearer token.
    def test_saya_requires_authentication(self) -> None:
        response = self.client.get("/saya")

        self.assertEqual(response.status_code, 401)

    # Menolak token yang identitas karyawannya sudah tidak ada di database.
    def test_saya_rejects_identity_missing_from_database(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "DELETED001",
            "role": "karyawan",
        }

        response = self.client.get("/saya")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "User tidak ditemukan.")

    # Mendaftarkan endpoint profil dengan autentikasi bearer di OpenAPI.
    def test_saya_route_is_registered_as_authenticated(self) -> None:
        paths = app.openapi()["paths"]
        self.assertIn("/auth/login", paths)
        operation = paths["/saya"]["get"]

        self.assertIn("security", operation)


if __name__ == "__main__":
    unittest.main()
