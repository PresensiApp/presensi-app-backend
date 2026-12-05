from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime
from sqlmodel import Field, SQLModel

from app.core.time_utils import now_wib


class AttendanceLog(SQLModel, table=True):
    __tablename__ = "attendance_logs"
    __table_args__ = (
        CheckConstraint(
            "status IN "
            "('berhasil', 'ditolak_radius', 'ditolak_wajah', 'ditolak_lain')",
            name="ck_attendance_log_status_valid",
        ),
        CheckConstraint(
            "aksi IN ('masuk', 'pulang')",
            name="ck_attendance_log_aksi_valid",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(
        default=None,
        foreign_key="user.id",
        index=True,
    )
    aksi: str = Field(max_length=10)
    status: str = Field(max_length=20, index=True)
    keterangan: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    jarak_meter: float | None = Field(default=None, ge=0)
    jarak_wajah: float | None = Field(default=None, ge=0)
    dibuat_pada: datetime = Field(
        default_factory=now_wib,
        sa_type=DateTime(timezone=True),
        index=True,
    )
