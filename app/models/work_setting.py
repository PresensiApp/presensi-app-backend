from datetime import time

from sqlmodel import Field, SQLModel


class PengaturanKerja(SQLModel, table=True):
    id: int | None = Field(default=1, primary_key=True)
    jam_masuk: time = Field(default=time(8, 0))
    toleransi_menit: int = Field(default=15, ge=0, le=120)
    jam_pulang: time = Field(default=time(17, 0))
