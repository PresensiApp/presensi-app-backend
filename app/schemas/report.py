from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.attendance import AttendanceLogResponse


AttendanceStatus = Literal["tepat_waktu", "terlambat", "belum_absen"]
LogStatus = Literal[
    "berhasil",
    "ditolak_radius",
    "ditolak_wajah",
    "ditolak_lain",
]


class DailyAttendanceEntry(BaseModel):
    employee_id: str
    nama: str
    status: AttendanceStatus
    jam_masuk: datetime | None = None
    jam_pulang: datetime | None = None


class DailyAttendanceReport(BaseModel):
    tanggal: date
    total_karyawan: int = Field(ge=0)
    hadir: int = Field(ge=0)
    data: list[DailyAttendanceEntry]


class AttendanceLogReportEntry(AttendanceLogResponse):
    model_config = ConfigDict(from_attributes=True)

    user_id: int | None


LogSummaryReport = dict[str, int]
