import math

from sqlmodel import Session, col, select

from app.models.location import Location


# Menghitung jarak permukaan bumi antara dua koordinat dalam meter.
def haversine_distance_meters(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    earth_radius_meters = 6_371_000
    latitude_a_radians = math.radians(latitude_a)
    latitude_b_radians = math.radians(latitude_b)
    latitude_delta = math.radians(latitude_b - latitude_a)
    longitude_delta = math.radians(longitude_b - longitude_a)

    haversine_value = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(latitude_a_radians)
        * math.cos(latitude_b_radians)
        * math.sin(longitude_delta / 2) ** 2
    )
    haversine_value = min(1.0, max(0.0, haversine_value))
    return 2 * earth_radius_meters * math.asin(math.sqrt(haversine_value))


# Mencari lokasi aktif terdekat dan jaraknya dari koordinat pengguna.
def find_nearest_active_location(
    session: Session,
    latitude: float,
    longitude: float,
) -> tuple[Location, float] | None:
    locations = session.exec(
        select(Location).where(col(Location.is_active).is_(True))
    ).all()
    if not locations:
        return None

    distances = [
        (
            location,
            haversine_distance_meters(
                latitude,
                longitude,
                location.latitude,
                location.longitude,
            ),
        )
        for location in locations
    ]
    return min(distances, key=lambda item: item[1])
