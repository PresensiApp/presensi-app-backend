from datetime import datetime, time, timedelta
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select, update

from app.core.config import settings
from app.core.time_utils import now_wib
from app.models.attendance import Attendance
from app.models.location import Location
from app.models.user import User
from app.models.work_setting import PengaturanKerja
from app.services.face_service import extract_face_encoding, minimum_face_distance
from app.services.geofence_service import find_nearest_active_location
from app.services.log_service import record_attendance_log


AttendanceAction = Literal["masuk", "pulang"]


# Memvalidasi radius dan wajah secara berurutan serta mencatat penolakan.
def _verify_attendance_attempt(
    session: Session,
    user: User,
    action: AttendanceAction,
    latitude: float,
    longitude: float,
    image_bytes: bytes,
) -> tuple[Location, float, float]:
    nearest = find_nearest_active_location(session, latitude, longitude)
    if nearest is None:
        record_attendance_log(
            user.id,
            action,
            "ditolak_radius",
            latitude=latitude,
            longitude=longitude,
            keterangan="Belum ada lokasi kantor aktif",
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Belum ada lokasi kantor",
        )

    location, distance_meters = nearest
    if distance_meters > location.radius_meters:
        detail = (
            f"Di luar radius kantor "
            f"({round(distance_meters)} m dari {location.nama})"
        )
        record_attendance_log(
            user.id,
            action,
            "ditolak_radius",
            latitude=latitude,
            longitude=longitude,
            jarak_meter=distance_meters,
            keterangan=detail,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
        )

    if not user.face_encodings:
        record_attendance_log(
            user.id,
            action,
            "ditolak_lain",
            latitude=latitude,
            longitude=longitude,
            jarak_meter=distance_meters,
            keterangan="Wajah belum terdaftar",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Wajah belum terdaftar, hubungi admin",
        )

    try:
        new_encoding = extract_face_encoding(image_bytes)
    except HTTPException as exc:
        record_attendance_log(
            user.id,
            action,
            "ditolak_wajah",
            latitude=latitude,
            longitude=longitude,
            jarak_meter=distance_meters,
            keterangan=str(exc.detail),
        )
        raise

    try:
        face_distance = round(
            minimum_face_distance(user.face_encodings, new_encoding),
            3,
        )
    except RuntimeError as exc:
        record_attendance_log(
            user.id,
            action,
            "ditolak_lain",
            latitude=latitude,
            longitude=longitude,
            jarak_meter=distance_meters,
            keterangan="Data encoding wajah master tidak valid",
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Verifikasi wajah tidak dapat diproses.",
        ) from exc
    if face_distance > settings.FACE_THRESHOLD:
        record_attendance_log(
            user.id,
            action,
            "ditolak_wajah",
            latitude=latitude,
            longitude=longitude,
            jarak_meter=distance_meters,
            jarak_wajah=face_distance,
            keterangan="Wajah tidak cocok",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Wajah tidak cocok",
        )

    return location, distance_meters, face_distance


# Membuat catatan check-in setelah validasi duplikat, lokasi, dan wajah lulus.
def check_in(
    session: Session,
    user: User,
    latitude: float,
    longitude: float,
    image_bytes: bytes,
) -> Attendance:
    current_time = now_wib()
    today = current_time.date()
    if user.id is None:
        raise RuntimeError("User absensi belum tersimpan di database.")
    existing_attendance = session.exec(
        select(Attendance).where(
            Attendance.user_id == user.id,
            Attendance.tanggal == today,
        )
    ).first()
    if existing_attendance is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sudah check-in hari ini",
        )

    location, distance_meters, face_distance = _verify_attendance_attempt(
        session,
        user,
        "masuk",
        latitude,
        longitude,
        image_bytes,
    )
    if location.id is None:
        raise RuntimeError("Lokasi kantor belum tersimpan di database.")
    work_setting = session.get(PengaturanKerja, 1) or PengaturanKerja(id=1)
    arrival_time = work_setting.jam_masuk
    if isinstance(arrival_time, str):
        arrival_time = time.fromisoformat(arrival_time)
    deadline = datetime.combine(
        today,
        arrival_time,
        tzinfo=current_time.tzinfo,
    ) + timedelta(minutes=work_setting.toleransi_menit)
    attendance_status = (
        "tepat_waktu" if current_time <= deadline else "terlambat"
    )
    rounded_distance = round(distance_meters, 1)
    attendance = Attendance(
        user_id=user.id,
        location_id=location.id,
        tanggal=today,
        jam_masuk=current_time,
        status=attendance_status,
        jarak_meter=rounded_distance,
        jarak_masuk=rounded_distance,
    )
    session.add(attendance)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        record_attendance_log(
            user.id,
            "masuk",
            "ditolak_lain",
            latitude=latitude,
            longitude=longitude,
            jarak_meter=distance_meters,
            jarak_wajah=face_distance,
            keterangan="Konflik saat menyimpan check-in",
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Absensi bertentangan dengan data yang sudah tersimpan.",
        ) from exc

    session.refresh(attendance)
    record_attendance_log(
        user.id,
        "masuk",
        "berhasil",
        latitude=latitude,
        longitude=longitude,
        jarak_meter=rounded_distance,
        jarak_wajah=face_distance,
        keterangan=attendance_status,
    )
    return attendance


# Menyimpan check-out hanya setelah check-in hari ini dan seluruh verifikasi lulus.
def check_out(
    session: Session,
    user: User,
    latitude: float,
    longitude: float,
    image_bytes: bytes,
) -> Attendance:
    current_time = now_wib()
    if user.id is None:
        raise RuntimeError("User absensi belum tersimpan di database.")
    attendance = session.exec(
        select(Attendance).where(
            Attendance.user_id == user.id,
            Attendance.tanggal == current_time.date(),
        )
    ).first()
    if attendance is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Belum check-in hari ini",
        )
    if attendance.jam_pulang is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sudah check-out hari ini",
        )

    _, distance_meters, face_distance = _verify_attendance_attempt(
        session,
        user,
        "pulang",
        latitude,
        longitude,
        image_bytes,
    )
    rounded_distance = round(distance_meters, 1)
    checkout_result = session.exec(
        update(Attendance)
        .where(
            col(Attendance.id) == attendance.id,
            col(Attendance.jam_pulang).is_(None),
        )
        .values(
            jam_pulang=current_time,
            jarak_pulang=rounded_distance,
        )
    )
    if checkout_result.rowcount != 1:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sudah check-out hari ini",
        )
    session.commit()
    session.refresh(attendance)
    record_attendance_log(
        user.id,
        "pulang",
        "berhasil",
        latitude=latitude,
        longitude=longitude,
        jarak_meter=rounded_distance,
        jarak_wajah=face_distance,
    )
    return attendance
