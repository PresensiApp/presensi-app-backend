from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.core.time_utils import now_wib


class Attendance(SQLModel, table=True):
    __tablename__ = "attendances"
    __table_args__ = (
        CheckConstraint(
            "status IN ('tepat_waktu', 'terlambat')",
            name="ck_attendance_status_valid",
        ),
        UniqueConstraint(
            "user_id",
            "tanggal",
            name="uq_attendance_user_tanggal",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    location_id: int = Field(foreign_key="location.id")
    tanggal: date = Field(index=True)
    jam_masuk: datetime = Field(sa_type=DateTime(timezone=True))
    jam_pulang: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
    )
    status: str = Field(max_length=20)
    jarak_meter: float | None = Field(default=None, ge=0)
    jarak_masuk: float | None = Field(default=None, ge=0)
    jarak_pulang: float | None = Field(default=None, ge=0)
