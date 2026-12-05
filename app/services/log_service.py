from typing import Literal

from sqlmodel import Session

from app.db.session import engine
from app.models.attendance_log import AttendanceLog


# Menyimpan satu percobaan absensi dengan transaksi database mandiri.
def record_attendance_log(
    user_id: int | None,
    jenis: Literal["masuk", "pulang"],
    hasil: Literal[
        "berhasil",
        "ditolak_radius",
        "ditolak_wajah",
        "ditolak_lain",
    ],
    *,
    latitude: float | None = None,
    longitude: float | None = None,
    jarak_meter: float | None = None,
    jarak_wajah: float | None = None,
    keterangan: str | None = None,
) -> None:
    with Session(engine) as session:
        session.add(
            AttendanceLog(
                user_id=user_id,
                aksi=jenis,
                status=hasil,
                latitude=latitude,
                longitude=longitude,
                jarak_meter=jarak_meter,
                jarak_wajah=jarak_wajah,
                keterangan=keterangan,
            )
        )
        session.commit()
