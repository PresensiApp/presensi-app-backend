from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlmodel import Session

from app.db.session import get_session
from app.schemas.auth import TokenResponse
from app.services.auth_service import login


router = APIRouter(prefix="/auth", tags=["Autentikasi"])


@router.post("/login", response_model=TokenResponse)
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
