import httpx
import logging
from langchain_core.tools import tool

logger = logging.getLogger(__name__)


WEATHER_CODE_TO_TEXT = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
}


def _clothes_suggestion(temp_c: float, weather_text: str) -> str:
    if temp_c >= 30:
        return "T-shirt, shorts, sun hat, and hydration"
    if temp_c >= 22:
        return "Light shirt and breathable pants"
    if temp_c >= 14:
        return "Long sleeves with a light jacket"
    if temp_c >= 6:
        return "Warm coat and layered clothing"
    return "Heavy coat, scarf, and gloves"


def _transport_suggestion(weather_text: str) -> str:
    lowered = weather_text.lower()
    if "rain" in lowered or "drizzle" in lowered or "thunder" in lowered:
        return "Take metro, taxi, or drive; carry an umbrella"
    if "snow" in lowered or "fog" in lowered:
        return "Prefer public transport; avoid high-speed driving"
    return "Walking, bike, or public transport are all fine"

@tool("get_weather_report")
def get_weather_report(city_name: str) -> str:
    """Return weather, clothing suggestion, and way to go out for a city.Current weather|Return weather report by city name including clothes and go-out suggestion"""
    city = city_name.strip()
    logger.debug("get_weather_report called", extra={"city": city})
    if not city:
        return "Please provide a city name for weather lookup."

    last_error = "unknown"
    for verify_tls in (True, False):
        try:
            with httpx.Client(timeout=12.0, verify=verify_tls) as client:
                logger.debug("Calling Open-Meteo geocoding", extra={"city": city, "verify_tls": verify_tls})
                geo_resp = client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": city, "count": 1, "language": "en", "format": "json"},
                )
                geo_resp.raise_for_status()
                geo_data = geo_resp.json()
                results = geo_data.get("results") or []
                if not results:
                    return f"No weather location found for {city}."

                top = results[0]
                lat = top.get("latitude")
                lon = top.get("longitude")
                resolved_city = top.get("name") or city
                country = top.get("country") or ""

                weather_resp = client.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": lat,
                        "longitude": lon,
                        "current": "temperature_2m,weather_code,wind_speed_10m",
                        "timezone": "auto",
                    },
                )
                weather_resp.raise_for_status()
                logger.debug("Open-Meteo weather lookup success", extra={"city": resolved_city, "country": country})
                weather_data = weather_resp.json()
                current = weather_data.get("current") or {}
                temp_c = float(current.get("temperature_2m", 0.0))
                weather_code = int(current.get("weather_code", 0))
                wind_kmh = float(current.get("wind_speed_10m", 0.0))
                weather_text = WEATHER_CODE_TO_TEXT.get(weather_code, "Unknown")

                clothes = _clothes_suggestion(temp_c=temp_c, weather_text=weather_text)
                go_out = _transport_suggestion(weather_text=weather_text)

                return (
                    f"Weather for {resolved_city}{', ' + country if country else ''}: {weather_text}, "
                    f"{temp_c:.1f}C, wind {wind_kmh:.1f} km/h. "
                    f"Suggested clothes: {clothes}. "
                    f"Way to go out: {go_out}."
                )
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            logger.debug("Open-Meteo weather lookup failed", extra={"city": city, "error": last_error})
            continue

    try:
        with httpx.Client(timeout=12.0) as client:
            logger.debug("Calling wttr fallback", extra={"city": city})
            wttr_resp = client.get(f"http://wttr.in/{city}", params={"format": "j1"})
            wttr_resp.raise_for_status()
            payload = wttr_resp.json()
            current_rows = payload.get("current_condition") or []
            if current_rows:
                current = current_rows[0]
                temp_c = float(current.get("temp_C", 0.0))
                weather_rows = current.get("weatherDesc") or []
                weather_text = "Unknown"
                if weather_rows and isinstance(weather_rows[0], dict):
                    weather_text = weather_rows[0].get("value") or weather_text
                wind_kmh = float(current.get("windspeedKmph", 0.0))

                clothes = _clothes_suggestion(temp_c=temp_c, weather_text=weather_text)
                go_out = _transport_suggestion(weather_text=weather_text)

                return (
                    f"Weather for {city}: {weather_text}, {temp_c:.1f}C, wind {wind_kmh:.1f} km/h. "
                    f"Suggested clothes: {clothes}. "
                    f"Way to go out: {go_out}."
                )
    except Exception as fallback_exc:  # noqa: BLE001
        logger.debug("wttr fallback failed", extra={"city": city, "error": str(fallback_exc)})
        return f"Weather lookup failed for {city}: {last_error}; fallback failed: {fallback_exc}"

    return f"Weather lookup failed for {city}: {last_error}"
