from math import ceil
from threading import Lock
from time import monotonic
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status

from app.core.security import get_current_user


ATTENDANCE_COOLDOWN_SECONDS = 1.0
_last_requests: dict[tuple[str, str], float] = {}
_rate_limit_lock = Lock()


# Membatasi satu request absensi per pengguna dan endpoint dalam satu detik.
def _enforce_attendance_cooldown(employee_id: str, endpoint: str) -> None:
    current_time = monotonic()
    request_key = (employee_id, endpoint)

    with _rate_limit_lock:
        expired_keys = [
            key
            for key, last_request in _last_requests.items()
            if current_time - last_request >= ATTENDANCE_COOLDOWN_SECONDS
        ]
        for key in expired_keys:
            del _last_requests[key]

        last_request = _last_requests.get(request_key)
        if last_request is not None:
            retry_after = max(
                1,
                ceil(
                    ATTENDANCE_COOLDOWN_SECONDS
                    - (current_time - last_request)
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Terlalu sering mengirim absensi. Coba lagi sebentar.",
                headers={"Retry-After": str(retry_after)},
            )

        _last_requests[request_key] = current_time


# Mengautentikasi pengguna dan menerapkan cooldown pada route absensi.
def limit_attendance_requests(
    request: Request,
    identity: Annotated[dict[str, Any], Depends(get_current_user)],
) -> dict[str, Any]:
    employee_id = identity.get("sub")
    if not isinstance(employee_id, str) or not employee_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak memiliki identitas pengguna yang valid.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    _enforce_attendance_cooldown(employee_id, request.url.path)
    return identity
