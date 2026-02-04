import pandas as pd
from typing import Callable, Optional


def compute_stop_points(points_df: pd.DataFrame, interval_km: float) -> pd.DataFrame:
    """
    Compute fuel stop locations along a route at specified intervals.
    
    Args:
        points_df: DataFrame with columns: dist_km (cumulative), lat, lon, filename
        interval_km: Target distance between stops in km
    
    Returns:
        DataFrame with columns: stop_number, target_km, actual_km, lat, lon
        Returns empty DataFrame if no stops are needed or points_df is empty
    """
    if len(points_df) == 0:
        return pd.DataFrame(columns=['stop_number', 'target_km', 'actual_km', 'lat', 'lon'])
    
    total_distance = points_df['dist_km'].iloc[-1]
    
    if total_distance <= interval_km:
        # No stops needed for short routes
        return pd.DataFrame(columns=['stop_number', 'target_km', 'actual_km', 'lat', 'lon'])
    
    stops = []
    used_indices = set()  # Track used indices to avoid duplicates
    stop_number = 1
    target_km = interval_km
    
    while target_km < total_distance:
        # Find the row index with dist_km closest to target_km
        diff = (points_df['dist_km'] - target_km).abs()
        idx = diff.idxmin()
        
        # Skip if this point was already used (duplicate)
        if idx not in used_indices:
            used_indices.add(idx)
            
            stop = {
                'stop_number': stop_number,
                'target_km': round(target_km, 1),
                'actual_km': round(points_df.loc[idx, 'dist_km'], 1),
                'lat': points_df.loc[idx, 'lat'],
                'lon': points_df.loc[idx, 'lon']
            }
            
            stops.append(stop)
            stop_number += 1
        
        target_km += interval_km
    
    if not stops:
        return pd.DataFrame(columns=['stop_number', 'target_km', 'actual_km', 'lat', 'lon'])
    
    return pd.DataFrame(stops)


def add_place_names(
    stops_df: pd.DataFrame,
    geocoder_fn: Callable[[float, float], Optional[str]]
) -> pd.DataFrame:
    """
    Add place names to stops DataFrame using a geocoding function.
    
    Args:
        stops_df: DataFrame with columns including lat, lon
        geocoder_fn: Function that takes (lat, lon) and returns place name or None
    
    Returns:
        DataFrame with added 'place_name' column
    """
    if len(stops_df) == 0:
        stops_df['place_name'] = []
        return stops_df
    
    # Create a copy to avoid modifying the original
    result_df = stops_df.copy()
    
    # Add place names
    place_names = []
    for _, row in result_df.iterrows():
        place = geocoder_fn(row['lat'], row['lon'])
        place_names.append(place if place is not None else '')
    
    result_df['place_name'] = place_names
    
    return result_df
