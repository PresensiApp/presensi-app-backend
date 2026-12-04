from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.security import get_current_user, require_admin
from app.db.session import get_session
from app.models.location import Location
from app.models.work_setting import PengaturanKerja
from app.schemas.location import (
    LocationCheckResponse,
    LocationCreate,
    LocationResponse,
    LocationUpdate,
    PositionInput,
)
from app.schemas.work_setting import WorkSettingResponse, WorkSettingUpdate
from app.services.geofence_service import find_nearest_active_location


router = APIRouter(tags=["Lokasi dan Pengaturan Kerja"])


@router.get("/locations", response_model=list[LocationResponse])
# Menampilkan daftar lokasi kantor yang tersimpan khusus untuk admin.
def list_locations(
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> list[Location]:
    return list(session.exec(select(Location)).all())


@router.post(
    "/locations",
    response_model=LocationResponse,
    status_code=status.HTTP_201_CREATED,
)
# Menyimpan lokasi kantor baru setelah koordinat dan radius tervalidasi schema.
def create_location(
    location_data: LocationCreate,
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> Location:
    location = Location(**location_data.model_dump())
    session.add(location)
    session.commit()
    session.refresh(location)
    return location


@router.get("/locations/{location_id}", response_model=LocationResponse)
# Mengambil detail satu lokasi berdasarkan primary key.
def get_location(
    location_id: int,
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> Location:
    location = session.get(Location, location_id)
    if location is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lokasi tidak ditemukan.",
        )
    return location


@router.patch("/locations/{location_id}", response_model=LocationResponse)
# Memperbarui sebagian field lokasi tanpa mengubah field yang tidak dikirim.
def update_location(
    location_id: int,
    location_data: LocationUpdate,
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> Location:
    location = session.get(Location, location_id)
    if location is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lokasi tidak ditemukan.",
        )

    updates = location_data.model_dump(exclude_unset=True)
    if any(value is None for value in updates.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Field lokasi yang dikirim tidak boleh null.",
        )
    for field, value in updates.items():
        setattr(location, field, value)

    session.commit()
    session.refresh(location)
    return location


@router.delete(
    "/locations/{location_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
# Menghapus lokasi yang tidak lagi dipakai oleh catatan absensi.
def delete_location(
    location_id: int,
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> Response:
    location = session.get(Location, location_id)
    if location is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lokasi tidak ditemukan.",
        )

    session.delete(location)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Lokasi tidak dapat dihapus karena masih dipakai data absensi.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/work-settings", response_model=WorkSettingResponse)
# Mengambil pengaturan jam kerja utama yang memiliki ID tetap 1.
def get_work_setting(
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> PengaturanKerja:
    work_setting = session.get(PengaturanKerja, 1)
    if work_setting is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pengaturan kerja belum tersedia.",
        )
    return work_setting


@router.patch("/work-settings", response_model=WorkSettingResponse)
# Mengubah sebagian pengaturan jam kerja atau membuat nilai default bila belum ada.
def update_work_setting(
    setting_data: WorkSettingUpdate,
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> PengaturanKerja:
    updates = setting_data.model_dump(exclude_unset=True)
    if any(value is None for value in updates.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Field pengaturan kerja yang dikirim tidak boleh null.",
        )

    work_setting = session.get(PengaturanKerja, 1)
    if work_setting is None:
        work_setting = PengaturanKerja(id=1)
        session.add(work_setting)
    for field, value in updates.items():
        setattr(work_setting, field, value)

    session.commit()
    session.refresh(work_setting)
    return work_setting


@router.post("/cek-lokasi", response_model=LocationCheckResponse)
# Memeriksa kantor aktif terdekat untuk koordinat pengguna yang sudah login.
def check_location(
    position: PositionInput,
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(get_current_user)],
) -> LocationCheckResponse:
    nearest = find_nearest_active_location(
        session,
        position.latitude,
        position.longitude,
    )
    if nearest is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Belum ada lokasi kantor",
        )

    location, distance_meters = nearest
    return LocationCheckResponse(
        kantor_terdekat=location.nama,
        jarak_meter=round(distance_meters, 1),
        radius_meter=location.radius_meters,
        di_dalam_radius=distance_meters <= location.radius_meters,
    )
