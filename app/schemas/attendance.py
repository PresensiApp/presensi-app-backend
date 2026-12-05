from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AttendanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    tanggal: date
    jam_masuk: datetime | None = None
    jam_pulang: datetime | None = None
    status: str | None = None
    jarak_masuk: float | None = Field(default=None, ge=0)
    jarak_pulang: float | None = Field(default=None, ge=0)


class AttendanceLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    waktu: datetime = Field(validation_alias="dibuat_pada")
    jenis: Literal["masuk", "pulang"] = Field(validation_alias="aksi")
    hasil: Literal[
        "berhasil",
        "ditolak_radius",
        "ditolak_wajah",
        "ditolak_lain",
    ] = Field(validation_alias="status")
    jarak_meter: float | None = Field(default=None, ge=0)
    jarak_wajah: float | None = Field(default=None, ge=0)
    keterangan: str | None = None
