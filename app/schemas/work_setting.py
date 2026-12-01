from datetime import time

from pydantic import BaseModel, ConfigDict, Field, field_validator


class WorkSettingUpdate(BaseModel):
    jam_masuk: time | None = None
    toleransi_menit: int | None = Field(default=None, ge=0, le=120)
    jam_pulang: time | None = None

    @field_validator("jam_masuk", "jam_pulang")
    # Menolak waktu yang membawa informasi zona dan memastikan format WIB ditangani server.
    @classmethod
    def validate_server_time(cls, value: time | None) -> time | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("Waktu kerja tidak boleh menyertakan zona waktu.")
        return value


class WorkSettingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    jam_masuk: time
    toleransi_menit: int
    jam_pulang: time
