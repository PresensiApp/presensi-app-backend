from datetime import date
from pydantic import TypeAdapter
from sqlalchemy import func
from sqlmodel import Session, col, select

from app.models.attendance import Attendance
from app.models.attendance_log import AttendanceLog
from app.models.user import User
from app.schemas.report import (
    AttendanceStatus,
    AttendanceLogReportEntry,
    DailyAttendanceEntry,
    DailyAttendanceReport,
    LogStatus,
)


_attendance_status_adapter = TypeAdapter(AttendanceStatus)


# Menghasilkan rekap harian semua karyawan, termasuk yang belum absen.
def get_daily_attendance_report(
    session: Session,
    report_date: date,
) -> DailyAttendanceReport:
    statement = (
        select(User, Attendance)
        .outerjoin(
            Attendance,
            (col(Attendance.user_id) == col(User.id))
            & (col(Attendance.tanggal) == report_date),
        )
        .where(User.role == "karyawan")
        .order_by(col(User.employee_id), col(User.id))
    )
    rows = session.exec(statement).all()
    entries = [
        DailyAttendanceEntry(
            employee_id=user.employee_id,
            nama=user.nama,
            status=(
                "belum_absen"
                if attendance is None
                else _attendance_status_adapter.validate_python(attendance.status)
            ),
            jam_masuk=attendance.jam_masuk if attendance else None,
            jam_pulang=attendance.jam_pulang if attendance else None,
        )
        for user, attendance in rows
    ]
    return DailyAttendanceReport(
        tanggal=report_date,
        total_karyawan=len(entries),
        hadir=sum(attendance is not None for _, attendance in rows),
        data=entries,
    )


# Mengambil log terbaru dengan filter hasil opsional dan batas jumlah.
def get_attendance_logs(
    session: Session,
    *,
    result: LogStatus | None,
    limit: int,
) -> list[AttendanceLogReportEntry]:
    statement = select(AttendanceLog)
    if result is not None:
        statement = statement.where(AttendanceLog.status == result)
    statement = statement.order_by(
        col(AttendanceLog.dibuat_pada).desc(),
        col(AttendanceLog.id).desc(),
    ).limit(limit)
    return [
        AttendanceLogReportEntry.model_validate(log)
        for log in session.exec(statement).all()
    ]


# Menghitung banyaknya log untuk tiap hasil yang tercatat.
def get_attendance_log_summary(session: Session) -> dict[str, int]:
    statement = (
        select(AttendanceLog.status, func.count())
        .group_by(AttendanceLog.status)
        .order_by(col(AttendanceLog.status))
    )
    return {
        status: count
        for status, count in session.exec(statement).all()
    }
