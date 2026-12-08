from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    employee_id: str = Field(min_length=1, max_length=50)
    nama: str = Field(min_length=1, max_length=100)
    jabatan: str | None = Field(default=None, max_length=100)
    role: str = Field(default="karyawan", pattern="^(admin|karyawan)$")
    password: str = Field(min_length=6, max_length=72)


class UserUpdate(BaseModel):
    nama: str | None = Field(default=None, min_length=1, max_length=100)
    jabatan: str | None = Field(default=None, max_length=100)
    role: str | None = Field(default=None, pattern="^(admin|karyawan)$")
    password: str | None = Field(default=None, min_length=6, max_length=72)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: str
    nama: str
    jabatan: str | None = None
    role: str


class FaceRegistrationResponse(BaseModel):
    jumlah_foto: int
