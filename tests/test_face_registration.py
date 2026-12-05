import asyncio
import json
import unittest
from io import BytesIO
from unittest.mock import patch

import numpy as np
from fastapi import HTTPException, UploadFile
from PIL import Image
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.main import app
from app.models.user import User
from app.routers.user_router import register_user_faces
from app.services.face_service import (
    extract_face_encoding,
    minimum_face_distance,
)


class FaceRegistrationTests(unittest.TestCase):
    # Menyiapkan database SQLite sementara untuk menguji pendaftaran wajah.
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

    # Membuat bytes PNG kecil sebagai input gambar valid untuk test.
    def create_png_bytes(self) -> bytes:
        image_buffer = BytesIO()
        Image.new("RGB", (800, 400), color="white").save(
            image_buffer,
            format="PNG",
        )
        return image_buffer.getvalue()

    # Mengecilkan foto sebelum encoding dan mengembalikan satu vektor 128-D.
    def test_extract_face_encoding_resizes_and_returns_128_values(self) -> None:
        image_bytes = self.create_png_bytes()
        encoding = np.zeros(128)

        with patch(
            "app.services.face_service.face_recognition.face_encodings",
            return_value=[encoding],
        ) as encode_faces:
            result = extract_face_encoding(image_bytes)

        self.assertEqual(len(result), 128)
        image_array = encode_faces.call_args.args[0]
        self.assertEqual(image_array.shape, (320, 640, 3))

    # Menolak input yang bukan gambar dan foto tanpa wajah tunggal.
    def test_extract_face_encoding_rejects_invalid_image_or_face_count(self) -> None:
        with self.assertRaises(HTTPException) as invalid_image:
            extract_face_encoding(b"not an image")
        self.assertEqual(invalid_image.exception.status_code, 400)
        self.assertEqual(
            invalid_image.exception.detail,
            "File bukan gambar yang valid",
        )

        image_bytes = self.create_png_bytes()
        with patch(
            "app.services.face_service.face_recognition.face_encodings",
            return_value=[],
        ):
            with self.assertRaises(HTTPException) as no_face:
                extract_face_encoding(image_bytes)
        self.assertEqual(no_face.exception.detail, "Wajah tak terdeteksi")

        with patch(
            "app.services.face_service.face_recognition.face_encodings",
            return_value=[np.zeros(128), np.ones(128)],
        ):
            with self.assertRaises(HTTPException) as multiple_faces:
                extract_face_encoding(image_bytes)
        self.assertEqual(
            multiple_faces.exception.detail,
            "Terdeteksi lebih dari satu wajah",
        )

    # Memilih jarak terdekat dari beberapa encoding master.
    def test_minimum_face_distance_returns_closest_encoding(self) -> None:
        stored_encodings = json.dumps([[0.0] * 128, [0.2] * 128])

        distance = minimum_face_distance(stored_encodings, [0.2] * 128)

        self.assertAlmostEqual(distance, 0.0, places=6)

    # Mengangkat error eksplisit jika data master wajah tidak valid.
    def test_minimum_face_distance_rejects_invalid_master_data(self) -> None:
        for stored_encodings in ("not json", json.dumps([[0.1] * 127])):
            with self.subTest(stored_encodings=stored_encodings):
                with self.assertRaises(RuntimeError):
                    minimum_face_distance(stored_encodings, [0.1] * 128)

    # Menyimpan semua encoding secara utuh dan mengembalikan jumlah foto.
    def test_register_user_faces_persists_encodings_and_count(self) -> None:
        user = User(
            employee_id="EMP001",
            nama="Karyawan",
            role="karyawan",
            password_hash="not-used-in-this-test",
        )
        self.session.add(user)
        self.session.commit()
        self.session.refresh(user)
        if user.id is None:
            self.fail("Database seharusnya memberikan ID untuk user baru.")
        photos = [
            UploadFile(filename="first.png", file=BytesIO(self.create_png_bytes())),
            UploadFile(filename="second.png", file=BytesIO(self.create_png_bytes())),
        ]
        expected_encodings = [[0.1] * 128, [0.2] * 128]

        with patch(
            "app.routers.user_router.extract_face_encoding",
            side_effect=expected_encodings,
        ):
            response = asyncio.run(
                register_user_faces(
                    user_id=user.id,
                    foto=photos,
                    session=self.session,
                    _={"sub": "ADM001", "role": "admin"},
                )
            )

        self.assertEqual(response.model_dump(), {"jumlah_foto": 2})
        refreshed_user = self.session.get(User, user.id)
        if refreshed_user is None or refreshed_user.face_encodings is None:
            self.fail("Encoding wajah seharusnya tersimpan pada user.")
        self.assertEqual(
            json.loads(refreshed_user.face_encodings),
            expected_encodings,
        )
        self.assertTrue(all(photo.file.closed for photo in photos))

    # Menolak jumlah foto di luar batas kontrak repository lama.
    def test_register_user_faces_rejects_photo_counts_outside_allowed_range(
        self,
    ) -> None:
        for count in (0, 4):
            with self.subTest(count=count):
                photos = [
                    UploadFile(
                        filename=f"{index}.png",
                        file=BytesIO(b"unused"),
                    )
                    for index in range(count)
                ]

                with self.assertRaises(HTTPException) as raised:
                    asyncio.run(
                        register_user_faces(
                            user_id=1,
                            foto=photos,
                            session=self.session,
                            _={"sub": "ADM001", "role": "admin"},
                        )
                    )

                self.assertEqual(raised.exception.status_code, 400)
                self.assertEqual(
                    raised.exception.detail,
                    "Kirim 1 sampai 3 foto",
                )
                self.assertTrue(all(photo.file.closed for photo in photos))

    # Mengembalikan 404 tanpa memproses foto jika user tidak ditemukan.
    def test_register_user_faces_returns_404_for_missing_user(self) -> None:
        photo = UploadFile(
            filename="photo.png",
            file=BytesIO(self.create_png_bytes()),
        )

        with self.assertRaises(HTTPException) as raised:
            asyncio.run(
                register_user_faces(
                    user_id=404,
                    foto=[photo],
                    session=self.session,
                    _={"sub": "ADM001", "role": "admin"},
                )
            )

        self.assertEqual(raised.exception.status_code, 404)

    # Memastikan endpoint dan proteksi admin tercantum pada OpenAPI.
    def test_face_registration_route_uses_admin_authentication(self) -> None:
        openapi = app.openapi()
        operation = openapi["paths"]["/users/{user_id}/wajah"]["post"]

        self.assertIn("security", operation)
        request_schema_ref = operation["requestBody"]["content"][
            "multipart/form-data"
        ]["schema"]["$ref"]
        request_schema_name = request_schema_ref.rsplit("/", 1)[-1]
        self.assertIn(
            "foto",
            openapi["components"]["schemas"][request_schema_name]["properties"],
        )

        response_schema_ref = operation["responses"]["200"]["content"][
            "application/json"
        ]["schema"]["$ref"]
        response_schema_name = response_schema_ref.rsplit("/", 1)[-1]
        self.assertEqual(
            list(
                openapi["components"]["schemas"][response_schema_name][
                    "properties"
                ]
            ),
            ["jumlah_foto"],
        )


if __name__ == "__main__":
    unittest.main()
