from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlmodel import Session, select

from app.core.security import get_current_user
from app.db.session import get_session
from app.models.user import User
from app.schemas.auth import TokenResponse
from app.schemas.user import UserResponse
from app.services.auth_service import login


router = APIRouter(tags=["Autentikasi"])


@router.post("/auth/login", response_model=TokenResponse)
# Menerima form OAuth2, lalu meneruskan autentikasi ke service.
def login_endpoint(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: Annotated[Session, Depends(get_session)],
) -> TokenResponse:
    return login(
        session,
        employee_id=form_data.username,
        password=form_data.password,
    )


@router.get("/saya", response_model=UserResponse)
# Mengambil profil publik user berdasarkan employee_id dari JWT aktif.
def get_my_profile(
    session: Annotated[Session, Depends(get_session)],
    identity: Annotated[dict[str, object], Depends(get_current_user)],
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
            detail="User tidak ditemukan.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
