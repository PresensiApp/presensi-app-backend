from sqlmodel import Session, select

from app.core.security import hash_password
from app.models.user import User
from app.models.work_setting import PengaturanKerja


# Membuat admin awal dan jam kerja default tanpa menggandakan data yang sudah ada.
def seed_initial_data(session: Session, admin_password: str) -> None:
    if not admin_password.strip():
        raise ValueError("Password admin awal wajib diisi.")

    admin = session.exec(
        select(User).where(User.employee_id == "ADM001")
    ).first()
    if admin is None:
        session.add(
            User(
                employee_id="ADM001",
                nama="Administrator",
                role="admin",
                password_hash=hash_password(admin_password),
            )
        )

    work_setting = session.get(PengaturanKerja, 1)
    if work_setting is None:
        session.add(PengaturanKerja(id=1))

    if admin is None or work_setting is None:
        session.commit()
