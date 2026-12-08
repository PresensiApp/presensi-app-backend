from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.core.security import require_admin
from app.core.time_utils import today_wib
from app.db.session import get_session
from app.schemas.report import (
    AttendanceLogReportEntry,
    DailyAttendanceReport,
    LogStatus,
    LogSummaryReport,
)
from app.services.report_service import (
    get_attendance_log_summary,
    get_attendance_logs,
    get_daily_attendance_report,
)


router = APIRouter(tags=["Laporan"])


# Menyajikan rekap presensi tanggal pilihan atau tanggal WIB hari ini.
@router.get("/laporan/harian", response_model=DailyAttendanceReport)
def daily_report(
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
    tanggal: date | None = None,
) -> DailyAttendanceReport:
    return get_daily_attendance_report(
        session,
        tanggal if tanggal is not None else today_wib(),
    )


# Menyajikan daftar log terbaru, dengan filter hasil dan limit tervalidasi.
@router.get("/laporan/log", response_model=list[AttendanceLogReportEntry])
def attendance_log_report(
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
    hasil: LogStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AttendanceLogReportEntry]:
    return get_attendance_logs(session, result=hasil, limit=limit)


# Menyajikan jumlah catatan audit yang dikelompokkan menurut hasilnya.
@router.get("/laporan/ringkasan-log", response_model=LogSummaryReport)
def attendance_log_summary(
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> LogSummaryReport:
    return get_attendance_log_summary(session)
