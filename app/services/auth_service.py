from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.core.security import create_access_token, verify_password
from app.models.user import User
from app.schemas.auth import TokenResponse


# Memvalidasi kredensial karyawan dan menerbitkan token akses JWT.
def login(
    session: Session,
    employee_id: str,
    password: str,
) -> TokenResponse:
    if len(password.encode("utf-8")) > 72:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ID karyawan atau password tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = session.exec(
        select(User).where(User.employee_id == employee_id)
    ).first()
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ID karyawan atau password tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(
        {"sub": user.employee_id, "role": user.role}
    )
    return TokenResponse(access_token=access_token)
