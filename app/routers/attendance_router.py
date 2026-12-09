from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlmodel import Session, col, select

from app.core.rate_limit import limit_attendance_requests
from app.core.security import get_current_user
from app.db.session import get_session
from app.models.attendance import Attendance
from app.models.user import User
from app.schemas.attendance import AttendanceResponse
from app.services.attendance_service import check_in as perform_check_in
from app.services.attendance_service import check_out as perform_check_out


router = APIRouter(tags=["Absensi"])


# Mengambil akun database dari subject JWT dan menolak token yang user-nya tiada.
def _load_authenticated_user(
    session: Session,
    identity: dict[str, object],
) -> User:
    employee_id = identity.get("sub")
    if not isinstance(employee_id, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak memiliki identitas pengguna yang valid.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = session.exec(
        select(User).where(User.employee_id == employee_id)
    ).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identitas pengguna pada token tidak ditemukan.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@router.post("/absen/masuk", response_model=AttendanceResponse)
# Meneruskan koordinat dan foto terunggah ke service check-in terautentikasi.
def check_in(
    latitude: Annotated[float, Form(ge=-90, le=90, allow_inf_nan=False)],
    longitude: Annotated[float, Form(ge=-180, le=180, allow_inf_nan=False)],
    foto: Annotated[UploadFile, File(...)],
    session: Annotated[Session, Depends(get_session)],
    identity: Annotated[
        dict[str, object],
        Depends(limit_attendance_requests),
    ],
) -> Attendance:
    try:
        user = _load_authenticated_user(session, identity)
        image_bytes = foto.file.read()
        return perform_check_in(
            session,
            user,
            latitude,
            longitude,
            image_bytes,
        )
    finally:
        foto.file.close()


@router.post("/absen/pulang", response_model=AttendanceResponse)
# Meneruskan koordinat dan foto terunggah ke service check-out terautentikasi.
def check_out(
    latitude: Annotated[float, Form(ge=-90, le=90, allow_inf_nan=False)],
    longitude: Annotated[float, Form(ge=-180, le=180, allow_inf_nan=False)],
    foto: Annotated[UploadFile, File(...)],
    session: Annotated[Session, Depends(get_session)],
    identity: Annotated[
        dict[str, object],
        Depends(limit_attendance_requests),
    ],
) -> Attendance:
    try:
        user = _load_authenticated_user(session, identity)
        image_bytes = foto.file.read()
        return perform_check_out(
            session,
            user,
            latitude,
            longitude,
            image_bytes,
        )
    finally:
        foto.file.close()


@router.get("/absen/saya", response_model=list[AttendanceResponse])
# Menampilkan riwayat absensi milik user yang identitasnya berasal dari JWT.
def list_my_attendances(
    session: Annotated[Session, Depends(get_session)],
    identity: Annotated[dict[str, object], Depends(get_current_user)],
) -> list[Attendance]:
    user = _load_authenticated_user(session, identity)
    return list(
        session.exec(
            select(Attendance)
            .where(Attendance.user_id == user.id)
            .order_by(col(Attendance.tanggal).desc())
        ).all()
    )
