import json
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

from app.core.security import hash_password, require_admin
from app.db.session import get_session
from app.models.user import User
from app.schemas.user import (
    FaceRegistrationResponse,
    UserCreate,
    UserResponse,
    UserUpdate,
)
from app.services.face_service import extract_face_encoding


router = APIRouter(prefix="/users", tags=["Pengguna"])


@router.get("", response_model=list[UserResponse])
# Menampilkan daftar user secara terbatas dan hanya untuk admin.
def list_users(
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
    offset: int = 0,
    limit: int = 100,
) -> list[User]:
    if offset < 0 or not 1 <= limit <= 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="offset harus >= 0 dan limit harus antara 1 sampai 100.",
        )
    return list(
        session.exec(select(User).offset(offset).limit(limit)).all()
    )


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
# Membuat akun baru dengan password yang di-hash sebelum disimpan.
def create_user(
    user_data: UserCreate,
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> User:
    if len(user_data.password.encode("utf-8")) > 72:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password tidak boleh lebih dari 72 byte.",
        )

    existing_user = session.exec(
        select(User).where(User.employee_id == user_data.employee_id)
    ).first()
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="ID karyawan sudah digunakan.",
        )

    user = User(
        employee_id=user_data.employee_id,
        nama=user_data.nama,
        jabatan=user_data.jabatan,
        role=user_data.role,
        password_hash=hash_password(user_data.password),
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Data user bertentangan dengan data yang sudah tersimpan.",
        ) from exc
    session.refresh(user)
    return user


@router.get("/{user_id}", response_model=UserResponse)
# Mengambil satu user berdasarkan primary key tanpa mengembalikan data rahasia.
def get_user(
    user_id: int,
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User tidak ditemukan.",
        )
    return user


@router.patch("/{user_id}", response_model=UserResponse)
# Memperbarui field user yang dikirim dan mempertahankan field lainnya.
def update_user(
    user_id: int,
    user_data: UserUpdate,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[dict, Depends(require_admin)],
) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User tidak ditemukan.",
        )

    updates = user_data.model_dump(exclude_unset=True)
    for field in ("nama", "role", "password"):
        if field in updates and updates[field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"{field} tidak boleh null.",
            )

    if (
        user.employee_id == current_user.get("sub")
        and updates.get("role") == "karyawan"
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admin tidak dapat menurunkan role akunnya sendiri.",
        )

    password = updates.pop("password", None)
    if password is not None:
        if len(password.encode("utf-8")) > 72:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Password tidak boleh lebih dari 72 byte.",
            )
        user.password_hash = hash_password(password)

    for field, value in updates.items():
        setattr(user, field, value)

    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Perubahan user bertentangan dengan data yang tersimpan.",
        ) from exc
    session.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
# Menghapus user jika tidak ada data transaksi yang masih merujuk kepadanya.
def delete_user(
    user_id: int,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[dict, Depends(require_admin)],
) -> Response:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User tidak ditemukan.",
        )
    if user.employee_id == current_user.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admin tidak dapat menghapus akunnya sendiri.",
        )

    session.delete(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User tidak dapat dihapus karena masih memiliki data terkait.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{user_id}/wajah",
    response_model=FaceRegistrationResponse,
)
# Menyimpan encoding dari satu sampai tiga foto untuk user yang dipilih admin.
async def register_user_faces(
    user_id: int,
    foto: Annotated[list[UploadFile], File(...)],
    session: Annotated[Session, Depends(get_session)],
    _: Annotated[dict, Depends(require_admin)],
) -> FaceRegistrationResponse:
    try:
        if not 1 <= len(foto) <= 3:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Kirim 1 sampai 3 foto",
            )

        user = session.get(User, user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User tidak ditemukan",
            )

        encodings = []
        for photo in foto:
            image_bytes = await photo.read()
            encodings.append(
                await run_in_threadpool(extract_face_encoding, image_bytes)
            )

        user.face_encodings = json.dumps(encodings)
        session.add(user)
        session.commit()
        return FaceRegistrationResponse(jumlah_foto=len(encodings))
    finally:
        for photo in foto:
            await photo.close()
