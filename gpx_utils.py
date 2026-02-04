import gpxpy
import gpxpy.gpx
import pandas as pd
import math
from typing import Optional
from datetime import datetime


def parse_gpx_bytes(gpx_bytes: bytes) -> gpxpy.gpx.GPX:
    """Parse GPX data from bytes."""
    return gpxpy.parse(gpx_bytes)


def extract_points(gpx: gpxpy.gpx.GPX) -> tuple[list[dict], str]:
    """
    Extract points from GPX, preferring trackpoints over routepoints.
    
    Returns:
        tuple of (points, gpx_kind) where:
        - points: list of dicts with keys: lat, lon, ele_m (optional), time (optional)
        - gpx_kind: 'TRACK', 'ROUTE_ONLY', or 'UNKNOWN'
    """
    points = []
    gpx_kind = 'UNKNOWN'
    
    # Try trackpoints first
    for track in gpx.tracks:
        for segment in track.segments:
            for point in segment.points:
                points.append({
                    'lat': point.latitude,
                    'lon': point.longitude,
                    'ele_m': point.elevation if point.elevation is not None else None,
                    'time': point.time if hasattr(point, 'time') and point.time is not None else None
                })
    
    if points:
        gpx_kind = 'TRACK'
        return points, gpx_kind
    
    # Fall back to routepoints
    for route in gpx.routes:
        for point in route.points:
            points.append({
                'lat': point.latitude,
                'lon': point.longitude,
                'ele_m': point.elevation if point.elevation is not None else None,
                'time': point.time if hasattr(point, 'time') and point.time is not None else None
            })
    
    if points:
        gpx_kind = 'ROUTE_ONLY'
    
    return points, gpx_kind


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great circle distance between two points on Earth.
    Returns distance in kilometres.
    """
    R = 6371.0  # Earth radius in km
    
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    
    return R * c


def points_to_df(points: list[dict], filename: str) -> pd.DataFrame:
    """
    Convert points to DataFrame with cumulative distance.
    
    Columns: filename, lat, lon, ele_m, time, dist_km (cumulative)
    """
    df = pd.DataFrame(points)
    df['filename'] = filename
    
    # Ensure all expected columns exist
    for col in ['lat', 'lon', 'ele_m', 'time']:
        if col not in df.columns:
            df[col] = None
    
    # Calculate cumulative distance
    df['dist_km'] = 0.0
    for i in range(1, len(df)):
        segment_dist = haversine_km(
            df.loc[i-1, 'lat'], df.loc[i-1, 'lon'],
            df.loc[i, 'lat'], df.loc[i, 'lon']
        )
        df.loc[i, 'dist_km'] = df.loc[i-1, 'dist_km'] + segment_dist
    
    # Reorder columns
    df = df[['filename', 'lat', 'lon', 'ele_m', 'time', 'dist_km']]
    
    return df


def summarise_ride(points_df: pd.DataFrame, filename: str, gpx_kind: str) -> dict:
    """
    Create summary statistics from points DataFrame.
    
    Returns dict with:
        filename, gpx_kind, distance_km, has_elevation, elev_gain_m,
        has_time, moving_time_min, avg_speed_kmh
    """
    distance_km = points_df['dist_km'].iloc[-1] if len(points_df) > 0 else 0.0
    
    # Elevation analysis
    has_elevation = points_df['ele_m'].notna().any()
    elev_gain_m = 0.0
    if has_elevation:
        for i in range(1, len(points_df)):
            prev_ele = points_df.loc[i-1, 'ele_m']
            curr_ele = points_df.loc[i, 'ele_m']
            if prev_ele is not None and curr_ele is not None:
                delta = curr_ele - prev_ele
                if delta > 0:
                    elev_gain_m += delta
    
    # Time analysis
    has_time = points_df['time'].notna().any()
    moving_time_min = None
    avg_speed_kmh = None
    
    if has_time:
        time_points = points_df[points_df['time'].notna()]['time'].tolist()
        if len(time_points) >= 10:
            # Calculate time difference in minutes
            time_diff = (time_points[-1] - time_points[0]).total_seconds() / 60.0
            moving_time_min = time_diff
            
            if moving_time_min > 0:
                avg_speed_kmh = (distance_km / moving_time_min) * 60.0
    
    return {
        'filename': filename,
        'gpx_kind': gpx_kind,
        'distance_km': round(distance_km, 2),
        'has_elevation': has_elevation,
        'elev_gain_m': round(elev_gain_m, 1),
        'has_time': has_time,
        'moving_time_min': round(moving_time_min, 1) if moving_time_min is not None else None,
        'avg_speed_kmh': round(avg_speed_kmh, 1) if avg_speed_kmh is not None else None
    }
