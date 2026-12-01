from sqlalchemy import CheckConstraint
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'karyawan')",
            name="ck_user_role_valid",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    employee_id: str = Field(index=True, unique=True, max_length=50)
    nama: str = Field(max_length=100)
    jabatan: str | None = Field(default=None, max_length=100)
    role: str = Field(default="karyawan", max_length=20)
    password_hash: str = Field(max_length=255)
    face_encodings: str | None = Field(default=None)
