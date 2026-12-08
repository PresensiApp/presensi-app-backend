import unittest

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.main import app
from app.models.location import Location
from app.routers.location_router import check_location
from app.schemas.location import PositionInput
from app.services.geofence_service import (
    find_nearest_active_location,
    haversine_distance_meters,
)


class GeofenceTests(unittest.TestCase):
    # Menyiapkan database SQLite sementara untuk setiap test.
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

    # Memastikan koordinat yang sama menghasilkan jarak nol.
    def test_haversine_distance_is_zero_for_same_coordinates(self) -> None:
        self.assertEqual(
            haversine_distance_meters(-6.2, 106.8, -6.2, 106.8),
            0,
        )

    # Menjaga hasil perhitungan tetap valid untuk koordinat antipodal.
    def test_haversine_distance_handles_antipodal_coordinates(self) -> None:
        distance = haversine_distance_meters(0, 0, 0, 180)

        self.assertAlmostEqual(distance, 20_015_086.8, delta=0.1)

    # Memilih lokasi aktif terdekat dan mengabaikan lokasi nonaktif.
    def test_find_nearest_active_location_ignores_inactive_locations(self) -> None:
        inactive_location = Location(
            nama="Nonaktif terdekat",
            latitude=0,
            longitude=0,
            is_active=False,
        )
        active_location = Location(
            nama="Aktif terdekat",
            latitude=0,
            longitude=0.0001,
            is_active=True,
        )
        self.session.add_all([inactive_location, active_location])
        self.session.commit()

        nearest = find_nearest_active_location(self.session, 0, 0)

        if nearest is None:
            self.fail("Lokasi aktif seharusnya ditemukan.")
        location, distance = nearest
        self.assertEqual(location.nama, "Aktif terdekat")
        self.assertAlmostEqual(distance, 11.1, delta=0.1)

    # Mempertahankan nama dan nilai field response endpoint pengecekan lokasi.
    def test_check_location_returns_legacy_response_fields(self) -> None:
        self.session.add(
            Location(
                nama="Kantor Pusat",
                latitude=0,
                longitude=0.0001,
                radius_meters=10,
                is_active=True,
            )
        )
        self.session.commit()

        result = check_location(
            PositionInput(latitude=0, longitude=0),
            self.session,
            {"sub": "EMP001", "role": "karyawan"},
        )

        self.assertEqual(
            result.model_dump(),
            {
                "kantor_terdekat": "Kantor Pusat",
                "jarak_meter": 11.1,
                "radius_meter": 10,
                "di_dalam_radius": False,
            },
        )

    # Mengembalikan HTTP 404 jika belum ada lokasi aktif.
    def test_check_location_returns_404_without_active_locations(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            check_location(
                PositionInput(latitude=0, longitude=0),
                self.session,
                {"sub": "EMP001", "role": "karyawan"},
            )

        self.assertEqual(raised.exception.status_code, 404)

    # Menolak koordinat tidak valid dan nilai non-finite.
    def test_position_input_rejects_invalid_coordinates(self) -> None:
        with self.assertRaises(ValidationError):
            PositionInput(latitude=91, longitude=0)

        with self.assertRaises(ValidationError):
            PositionInput(latitude=float("nan"), longitude=0)

    # Memastikan route terdaftar dengan skema autentikasi bearer.
    def test_check_location_route_is_registered_and_authenticated(self) -> None:
        operation = app.openapi()["paths"]["/cek-lokasi"]["post"]

        self.assertIn("security", operation)
