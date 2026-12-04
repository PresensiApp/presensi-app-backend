from pydantic import BaseModel, ConfigDict, Field


class LocationCreate(BaseModel):
    nama: str = Field(min_length=1, max_length=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    radius_meters: int = Field(default=50, ge=10, le=1000)
    is_active: bool = True


class LocationUpdate(BaseModel):
    nama: str | None = Field(default=None, min_length=1, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_meters: int | None = Field(default=None, ge=10, le=1000)
    is_active: bool | None = None


class LocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nama: str
    latitude: float
    longitude: float
    radius_meters: int
    is_active: bool


class PositionInput(BaseModel):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class LocationCheckResponse(BaseModel):
    kantor_terdekat: str
    jarak_meter: float
    radius_meter: int
    di_dalam_radius: bool
