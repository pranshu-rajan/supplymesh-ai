"""External public API integrations with thread-safe TTL caching and safe fallbacks.

Integrates:
- Open-Meteo (zero-key live weather risk for warehouses and routes)
- GDELT DOC 2.0 (zero-key global supply chain disruption feed & timeline)
- Tavily Search (optional free-tier web intelligence with GDELT fallback)
- Frankfurter API (zero-key daily ECB foreign exchange rates)
- OpenRouteService / OSRM & Photon (road-network polylines and geocoding)
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any

import httpx

from app.core.config import get_settings

_CACHE_LOCK = threading.Lock()
_TTL_CACHE: dict[str, tuple[float, Any]] = {}
_MAX_CACHE_ENTRIES = 256

WMO_WEATHER_LABELS: dict[int, str] = {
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
    80: "Rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Severe thunderstorm with hail",
}


def _cache_get(key: str) -> Any | None:
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _TTL_CACHE.get(key)
        if not entry:
            return None
        expires_at, payload = entry
        if now >= expires_at:
            _TTL_CACHE.pop(key, None)
            return None
        return payload


def _cache_set(key: str, payload: Any, ttl_seconds: int) -> None:
    now = time.monotonic()
    with _CACHE_LOCK:
        if len(_TTL_CACHE) >= _MAX_CACHE_ENTRIES:
            oldest_key = min(_TTL_CACHE.items(), key=lambda item: item[1][0])[0]
            _TTL_CACHE.pop(oldest_key, None)
        _TTL_CACHE[key] = (now + ttl_seconds, payload)


def clear_external_intel_cache() -> None:
    """Clear in-memory TTL cache (used in automated tests)."""
    with _CACHE_LOCK:
        _TTL_CACHE.clear()


def _classify_weather_severity(
    weather_code: int | None,
    wind_gusts_kmh: float | None,
    precip_prob_pct: float | None,
    precip_mm: float | None,
) -> tuple[str, str]:
    code = weather_code or 0
    gusts = wind_gusts_kmh or 0.0
    prob = precip_prob_pct or 0.0
    rain = precip_mm or 0.0

    if code in {65, 75, 82, 95, 96, 99} or gusts >= 60.0 or rain >= 15.0:
        return (
            "severe",
            "Severe weather disruption risk detected (storms, heavy precipitation, or high gusts).",
        )
    if code in {45, 48, 63, 73, 81} or gusts >= 40.0 or prob >= 70.0 or rain >= 5.0:
        return (
            "advisory",
            "Weather advisory: moderate rain, fog, or elevated winds may slow transit.",
        )
    return ("normal", "Favorable operating weather conditions.")


def fetch_weather_risk(latitude: float, longitude: float) -> dict[str, Any]:
    """Fetch live weather and 3-day transit outlook from Open-Meteo (zero-key)."""
    lat_r = round(float(latitude), 2)
    lon_r = round(float(longitude), 2)
    cache_key = f"weather:{lat_r}:{lon_r}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    settings = get_settings()
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat_r,
        "longitude": lon_r,
        "current": "temperature_2m,precipitation,wind_speed_10m,wind_gusts_10m,weather_code",
        "daily": "precipitation_probability_max,wind_speed_10m_max",
        "forecast_days": 3,
        "timezone": "UTC",
    }
    try:
        with httpx.Client(timeout=settings.external_api_timeout_seconds) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

        current = data.get("current", {})
        daily = data.get("daily", {})
        code = current.get("weather_code")
        gusts = current.get("wind_gusts_10m")
        precip = current.get("precipitation")
        probs = daily.get("precipitation_probability_max") or []
        max_prob = max([p for p in probs if p is not None], default=0.0)

        severity, advisory = _classify_weather_severity(code, gusts, max_prob, precip)
        result = {
            "status": "live",
            "source": "open-meteo",
            "attribution": "Weather data by Open-Meteo (CC BY 4.0)",
            "latitude": lat_r,
            "longitude": lon_r,
            "condition": WMO_WEATHER_LABELS.get(int(code), "Mixed conditions")
            if code is not None
            else "Unknown",
            "temperature_c": current.get("temperature_2m"),
            "wind_speed_kmh": current.get("wind_speed_10m"),
            "wind_gusts_kmh": gusts,
            "precipitation_mm": precip,
            "max_3d_precip_prob_pct": max_prob,
            "severity": severity,
            "advisory": advisory,
        }
        _cache_set(cache_key, result, ttl_seconds=3600)
        return result
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "open-meteo",
            "attribution": "Weather data by Open-Meteo (CC BY 4.0)",
            "latitude": lat_r,
            "longitude": lon_r,
            "condition": "Unavailable",
            "temperature_c": None,
            "wind_speed_kmh": None,
            "wind_gusts_kmh": None,
            "precipitation_mm": None,
            "max_3d_precip_prob_pct": None,
            "severity": "unknown",
            "advisory": f"Live weather unavailable ({type(exc).__name__}).",
        }


def fetch_gdelt_disruptions(
    query: str = (
        '("supply chain disruption" OR "port congestion" '
        'OR "freight strike" OR "shipping delay")'
    ),
    timespan: str = "7days",
    max_records: int = 12,
) -> dict[str, Any]:
    """Query zero-key GDELT DOC 2.0 API for live global supply chain news and volume."""
    clean_q = query.strip() or '("supply chain disruption" OR "port congestion")'
    cache_key = f"gdelt:{clean_q}:{timespan}:{max_records}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    settings = get_settings()
    endpoint = "https://api.gdeltproject.org/api/v2/doc/doc"
    articles: list[dict[str, Any]] = []
    timeline: list[dict[str, Any]] = []

    try:
        with httpx.Client(timeout=settings.external_api_timeout_seconds) as client:
            art_resp = client.get(
                endpoint,
                params={
                    "query": clean_q,
                    "mode": "ArtList",
                    "maxrecords": min(max_records, 25),
                    "timespan": timespan,
                    "format": "json",
                    "sort": "DateDesc",
                },
            )
            art_resp.raise_for_status()
            art_json = art_resp.json()
            for item in art_json.get("articles", [])[:max_records]:
                articles.append(
                    {
                        "title": item.get("title") or "Untitled update",
                        "url": item.get("url") or "",
                        "source": item.get("domain") or "GDELT",
                        "published_at": item.get("seendate") or "",
                        "country": item.get("sourcecountry") or "",
                        "snippet": None,
                    }
                )

            tl_resp = client.get(
                endpoint,
                params={
                    "query": clean_q,
                    "mode": "TimelineVol",
                    "timespan": timespan,
                    "format": "json",
                },
            )
            if tl_resp.status_code == 200:
                tl_json = tl_resp.json()
                series = (tl_json.get("timeline") or [{}])[0].get("data", [])
                for pt in series[-14:]:
                    timeline.append(
                        {
                            "date": str(pt.get("date", ""))[:10],
                            "volume_pct": round(float(pt.get("value", 0.0)), 4),
                        }
                    )

        payload = {
            "status": "live",
            "provider": "gdelt_doc_2.0",
            "query": clean_q,
            "articles": articles,
            "timeline": timeline,
        }
        _cache_set(cache_key, payload, ttl_seconds=21600)
        return payload
    except Exception as exc:
        return {
            "status": "unavailable",
            "provider": "gdelt_doc_2.0",
            "query": clean_q,
            "articles": [],
            "timeline": [],
            "error": f"GDELT query unavailable ({type(exc).__name__}).",
        }


def search_disruptions_smart(
    query: str,
    *,
    prefer_tavily: bool = False,
    max_results: int = 8,
) -> dict[str, Any]:
    """Use Tavily Search API when requested and configured, else fall back cleanly to GDELT."""
    settings = get_settings()
    clean_q = query.strip() or "global supply chain port congestion shipping disruption"

    if prefer_tavily and settings.tavily_api_key.strip():
        cache_key = f"tavily:{clean_q}:{max_results}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
        try:
            with httpx.Client(timeout=settings.external_api_timeout_seconds) as client:
                resp = client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": settings.tavily_api_key.strip(),
                        "query": clean_q,
                        "search_depth": "basic",
                        "topic": "news",
                        "max_results": min(max_results, 10),
                        "include_answer": False,
                    },
                )
                resp.raise_for_status()
                raw = resp.json()
            articles = [
                {
                    "title": r.get("title") or "Untitled result",
                    "url": r.get("url") or "",
                    "source": "Tavily Web Search",
                    "published_at": r.get("published_date") or "",
                    "country": "",
                    "snippet": (r.get("content") or "")[:320],
                }
                for r in raw.get("results", [])
            ]
            payload = {
                "status": "live",
                "provider": "tavily",
                "query": clean_q,
                "articles": articles,
                "timeline": [],
            }
            _cache_set(cache_key, payload, ttl_seconds=21600)
            return payload
        except Exception:
            # Graceful fallback to zero-key GDELT if Tavily quota/network fails
            pass

    return fetch_gdelt_disruptions(query=clean_q, max_records=max_results)


def fetch_fx_rates(base_currency: str = "USD") -> dict[str, Any]:
    """Fetch daily ECB FX rates via zero-key Frankfurter API."""
    base = base_currency.strip().upper()[:3] or "USD"
    cache_key = f"fx:{base}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    settings = get_settings()
    targets = ["USD", "EUR", "GBP", "INR", "JPY", "CAD", "AUD", "SGD"]
    to_list = ",".join(c for c in targets if c != base)
    try:
        with httpx.Client(timeout=settings.external_api_timeout_seconds) as client:
            resp = client.get(
                "https://api.frankfurter.app/latest",
                params={"from": base, "to": to_list},
            )
            resp.raise_for_status()
            data = resp.json()
        rates = dict(data.get("rates", {}))
        rates[base] = 1.0
        payload = {
            "status": "live",
            "source": "frankfurter_ecb",
            "base": data.get("base", base),
            "date": data.get("date"),
            "rates": rates,
        }
        _cache_set(cache_key, payload, ttl_seconds=86400)
        return payload
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "frankfurter_ecb",
            "base": base,
            "date": None,
            "rates": {base: 1.0},
            "error": f"FX rates unavailable ({type(exc).__name__}).",
        }


def geocode_places(query: str, limit: int = 5) -> dict[str, Any]:
    """Geocode cities, ports, or addresses via OpenRouteService or Photon OSM."""
    clean = query.strip()
    if len(clean) < 2:
        return {"status": "ok", "source": "none", "results": []}

    cache_key = f"geo:{clean.lower()}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    settings = get_settings()
    results: list[dict[str, Any]] = []
    source = "photon_osm"

    if settings.ors_api_key.strip():
        try:
            with httpx.Client(timeout=settings.external_api_timeout_seconds) as client:
                resp = client.get(
                    "https://api.openrouteservice.org/geocode/search",
                    params={
                        "api_key": settings.ors_api_key.strip(),
                        "text": clean,
                        "size": min(limit, 8),
                    },
                )
                resp.raise_for_status()
                feats = resp.json().get("features", [])
                for f in feats:
                    coords = f.get("geometry", {}).get("coordinates", [])
                    props = f.get("properties", {})
                    if len(coords) >= 2:
                        results.append(
                            {
                                "label": props.get("label") or props.get("name") or clean,
                                "city": props.get("locality") or props.get("region") or "",
                                "country": props.get("country_a") or props.get("country") or "",
                                "latitude": round(float(coords[1]), 6),
                                "longitude": round(float(coords[0]), 6),
                            }
                        )
                source = "openrouteservice"
        except Exception:
            results = []

    if not results:
        try:
            with httpx.Client(timeout=settings.external_api_timeout_seconds) as client:
                resp = client.get(
                    "https://photon.komoot.io/api/",
                    params={"q": clean, "limit": min(limit, 8)},
                )
                resp.raise_for_status()
                feats = resp.json().get("features", [])
                for f in feats:
                    coords = f.get("geometry", {}).get("coordinates", [])
                    props = f.get("properties", {})
                    if len(coords) >= 2:
                        parts = [
                            p
                            for p in [
                                props.get("name"),
                                props.get("city"),
                                props.get("state"),
                                props.get("country"),
                            ]
                            if p
                        ]
                        results.append(
                            {
                                "label": ", ".join(dict.fromkeys(parts)) or clean,
                                "city": props.get("city") or props.get("name") or "",
                                "country": props.get("countrycode") or props.get("country") or "",
                                "latitude": round(float(coords[1]), 6),
                                "longitude": round(float(coords[0]), 6),
                            }
                        )
                source = "photon_osm"
        except Exception as exc:
            return {
                "status": "unavailable",
                "source": "photon_osm",
                "results": [],
                "error": f"Geocoding unavailable ({type(exc).__name__}).",
            }

    payload = {"status": "live", "source": source, "results": results}
    _cache_set(cache_key, payload, ttl_seconds=86400)
    return payload


def fetch_road_route_geometry(
    waypoints_lat_lon: list[tuple[float, float]],
) -> dict[str, Any] | None:
    """Resolve driving road geometry [lat, lon][] via OpenRouteService or OSRM."""
    if len(waypoints_lat_lon) < 2:
        return None
    if os.environ.get("PYTEST_CURRENT_TEST") and not get_settings().ors_api_key.strip():
        return None

    rounded = [(round(lat, 5), round(lon, 5)) for lat, lon in waypoints_lat_lon]
    cache_key = "road:" + ";".join(f"{lat},{lon}" for lat, lon in rounded)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    settings = get_settings()
    timeout_s = min(settings.external_api_timeout_seconds, 4.5)

    # 1. Try OpenRouteService when ORS_API_KEY is configured
    if settings.ors_api_key.strip():
        try:
            ors_coords = [[lon, lat] for lat, lon in rounded]
            with httpx.Client(timeout=timeout_s) as client:
                resp = client.post(
                    "https://api.openrouteservice.org/v2/directions/driving-car/geojson",
                    headers={"Authorization": settings.ors_api_key.strip()},
                    json={"coordinates": ors_coords},
                )
                resp.raise_for_status()
                feat = resp.json()["features"][0]
                coords_lonlat = feat["geometry"]["coordinates"]
                summary = feat.get("properties", {}).get("summary", {})
                result = {
                    "distance_source": "openrouteservice",
                    "geometry": [[round(c[1], 5), round(c[0], 5)] for c in coords_lonlat],
                    "road_distance_km": round(float(summary.get("distance", 0.0)) / 1000.0, 2),
                    "road_duration_min": round(float(summary.get("duration", 0.0)) / 60.0, 1),
                }
                _cache_set(cache_key, result, ttl_seconds=21600)
                return result
        except Exception:
            pass

    # 2. Fallback to keyless OSRM public routing server
    try:
        coord_str = ";".join(f"{lon},{lat}" for lat, lon in rounded)
        with httpx.Client(timeout=timeout_s) as client:
            resp = client.get(
                f"https://router.project-osrm.org/route/v1/driving/{coord_str}",
                params={"overview": "simplified", "geometries": "geojson"},
            )
            resp.raise_for_status()
            data = resp.json()
            route = (data.get("routes") or [])[0]
            coords_lonlat = route["geometry"]["coordinates"]
            result = {
                "distance_source": "osrm_road_network",
                "geometry": [[round(c[1], 5), round(c[0], 5)] for c in coords_lonlat],
                "road_distance_km": round(float(route.get("distance", 0.0)) / 1000.0, 2),
                "road_duration_min": round(float(route.get("duration", 0.0)) / 60.0, 1),
            }
            _cache_set(cache_key, result, ttl_seconds=21600)
            return result
    except Exception:
        return None
