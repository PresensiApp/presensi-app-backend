from io import BytesIO
import json
import math

import face_recognition
import numpy as np
from fastapi import HTTPException, status
from PIL import Image, UnidentifiedImageError


MAX_IMAGE_SIDE = 640


# Mengubah foto menjadi satu encoding wajah 128 dimensi.
def extract_face_encoding(image_bytes: bytes) -> list[float]:
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            rgb_image = image.convert("RGB")
    except (
        Image.DecompressionBombError,
        OSError,
        UnidentifiedImageError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File bukan gambar yang valid",
        ) from exc

    rgb_image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    encodings = face_recognition.face_encodings(np.asarray(rgb_image))
    if not encodings:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Wajah tak terdeteksi",
        )
    if len(encodings) > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Terdeteksi lebih dari satu wajah",
        )

    encoding = encodings[0]
    if encoding.shape != (128,):
        raise RuntimeError("Encoder wajah menghasilkan dimensi yang tidak valid.")
    return encoding.tolist()


# Mengukur jarak wajah baru ke seluruh encoding master dan memilih yang terdekat.
def minimum_face_distance(
    stored_encodings: str,
    new_encoding: list[float],
) -> float:
    try:
        master_encodings = json.loads(stored_encodings)
        master_array = np.asarray(master_encodings, dtype=np.float64)
        new_array = np.asarray(new_encoding, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Data encoding wajah tersimpan tidak valid.") from exc

    if (
        master_array.ndim != 2
        or master_array.shape[0] == 0
        or master_array.shape[1] != 128
        or new_array.shape != (128,)
        or not np.isfinite(master_array).all()
        or not np.isfinite(new_array).all()
    ):
        raise RuntimeError("Data encoding wajah harus berisi vektor valid 128-D.")

    distances = face_recognition.face_distance(master_array, new_array)
    if distances.size == 0 or not math.isfinite(float(distances.min())):
        raise RuntimeError("Perhitungan jarak wajah menghasilkan nilai tidak valid.")
    return float(distances.min())
