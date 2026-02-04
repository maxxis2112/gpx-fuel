import requests
import sqlite3
import time
import json
from typing import Optional, Tuple, Callable
from datetime import datetime

# Global rate limiting state
_last_request_time = 0.0


def init_cache(db_path: str) -> None:
    """
    Initialize the geocoding cache database.
    
    Args:
        db_path: Path to SQLite database file
    
    Raises:
        sqlite3.Error: If database initialization fails
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cache (
            key TEXT PRIMARY KEY,
            lat REAL,
            lon REAL,
            place_name TEXT,
            raw_json TEXT,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def cache_get(db_path: str, key: str) -> Optional[str]:
    """
    Get place name from cache.
    
    Args:
        db_path: Path to SQLite database file
        key: Cache key (rounded coordinates)
    
    Returns:
        Place name if found in cache, None otherwise
    """
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT place_name FROM cache WHERE key = ?", (key,))
        result = cursor.fetchone()
        conn.close()
        
        if result:
            return result[0]
    except Exception:
        pass
    
    return None


def cache_set(
    db_path: str,
    key: str,
    lat: float,
    lon: float,
    place_name: str,
    raw_json: str
) -> None:
    """
    Store place name and metadata in cache.
    
    Args:
        db_path: Path to SQLite database file
        key: Cache key (rounded coordinates)
        lat: Latitude
        lon: Longitude
        place_name: Human-readable place name
        raw_json: Raw JSON response from geocoding service
    """
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        created_at = datetime.utcnow().isoformat()
        
        cursor.execute(
            "INSERT OR REPLACE INTO cache (key, lat, lon, place_name, raw_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (key, lat, lon, place_name, raw_json, created_at)
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def nominatim_reverse(
    lat: float,
    lon: float,
    user_agent: str,
    timeout: int = 20
) -> Tuple[Optional[str], Optional[str]]:
    """
    Reverse geocode coordinates using OpenStreetMap Nominatim.
    
    Args:
        lat: Latitude
        lon: Longitude
        user_agent: User-Agent string for HTTP request
        timeout: Request timeout in seconds
    
    Returns:
        Tuple of (place_name, raw_json) or (None, None) on failure
    """
    try:
        url = "https://nominatim.openstreetmap.org/reverse"
        params = {
            'format': 'jsonv2',
            'lat': lat,
            'lon': lon
        }
        headers = {
            'User-Agent': user_agent
        }
        
        response = requests.get(url, params=params, headers=headers, timeout=timeout)
        
        if response.status_code == 200:
            data = response.json()
            raw_json = json.dumps(data)
            
            # Extract place name
            address = data.get('address', {})
            place_name = (
                address.get('city') or
                address.get('town') or
                address.get('village') or
                address.get('hamlet') or
                address.get('suburb') or
                data.get('display_name', '')
            )
            
            if place_name:
                return place_name, raw_json
    
    except Exception:
        pass
    
    return None, None


def make_cached_geocoder(db_path: str, user_agent: str) -> Callable[[float, float], Optional[str]]:
    """
    Create a cached geocoding function with rate limiting.
    
    Args:
        db_path: Path to SQLite database file for caching
        user_agent: User-Agent string for HTTP requests
    
    Returns:
        Function that takes (lat, lon) and returns place name or None
    """
    global _last_request_time
    
    # Initialize cache database
    init_cache(db_path)
    
    def geocode(lat: float, lon: float) -> Optional[str]:
        """
        Geocode coordinates with caching and rate limiting.
        
        Args:
            lat: Latitude
            lon: Longitude
        
        Returns:
            Place name or None if lookup fails
        """
        global _last_request_time
        
        # Round coordinates to 4 decimals for cache key
        lat_rounded = round(lat, 4)
        lon_rounded = round(lon, 4)
        key = f"{lat_rounded},{lon_rounded}"
        
        # Check cache first
        cached_result = cache_get(db_path, key)
        if cached_result is not None:
            return cached_result
        
        # Rate limiting: ensure at least 1 second between requests
        time_since_last = time.time() - _last_request_time
        if time_since_last < 1.0:
            time.sleep(1.0 - time_since_last)
        
        # Make network request
        place_name, raw_json = nominatim_reverse(lat, lon, user_agent)
        _last_request_time = time.time()
        
        # Store in cache (even if None, to avoid repeated failed lookups)
        if place_name is not None and raw_json is not None:
            cache_set(db_path, key, lat_rounded, lon_rounded, place_name, raw_json)
        
        return place_name
    
    return geocode

