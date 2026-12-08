from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers.attendance_router import router as attendance_router
from app.routers.auth_router import router as auth_router
from app.routers.location_router import router as location_router
from app.routers.report_router import router as report_router
from app.routers.user_router import router as user_router


app = FastAPI(
    title="API Presensi",
    description="REST API presensi dengan pengelolaan master data dan autentikasi.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(user_router)
app.include_router(location_router)
app.include_router(attendance_router)
app.include_router(report_router)


@app.get("/", tags=["Status"])
# Memberikan respons ringan untuk memastikan aplikasi FastAPI aktif.
def read_root() -> dict[str, str]:
    return {"message": "API Presensi aktif"}
