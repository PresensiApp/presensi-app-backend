from io import BytesIO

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
