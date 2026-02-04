"""
Folium map generation for GPX route visualization.
"""

import folium
import pandas as pd
from typing import Optional

# Color palette for different rides
RIDE_COLORS = [
    '#FF6B6B',  # Red
    '#4ECDC4',  # Teal
    '#45B7D1',  # Blue
    '#FFA07A',  # Light Salmon
    '#98D8C8',  # Mint
    '#F7DC6F',  # Yellow
    '#BB8FCE',  # Purple
    '#85C1E2',  # Sky Blue
    '#F8B739',  # Orange
    '#52D726',  # Green
]


def make_folium_map(points_df: pd.DataFrame, ride_name: Optional[str] = None) -> folium.Map:
    """
    Create a Folium map with OpenStreetMap tiles showing GPS routes.
    
    Args:
        points_df: DataFrame with columns ['lat', 'lon', 'filename']
        ride_name: Optional filename to filter and show only one ride's route
        
    Returns:
        folium.Map object ready to render
    """
    
    # Filter by ride_name if specified
    if ride_name:
        df = points_df[points_df['filename'] == ride_name].copy()
        if len(df) == 0:
            # Return empty map centered on default location
            return folium.Map(location=[0, 0], zoom_start=2, tiles='OpenStreetMap')
    else:
        df = points_df.copy()
    
    if len(df) == 0:
        # Return empty map centered on default location
        return folium.Map(location=[0, 0], zoom_start=2, tiles='OpenStreetMap')
    
    # Calculate center point
    center_lat = df['lat'].mean()
    center_lon = df['lon'].mean()
    
    # Create map
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=10,
        tiles='OpenStreetMap'
    )
    
    # Get unique filenames
    filenames = df['filename'].unique()
    
    # Draw polyline for each file with different colors
    for idx, filename in enumerate(filenames):
        ride_df = df[df['filename'] == filename].copy()
        
        if len(ride_df) == 0:
            continue
        
        # Get coordinates for polyline
        coords = ride_df[['lat', 'lon']].values.tolist()
        
        # Choose color
        color = RIDE_COLORS[idx % len(RIDE_COLORS)]
        
        # Draw polyline
        folium.PolyLine(
            coords,
            color=color,
            weight=3,
            opacity=0.8,
            popup=filename,
            tooltip=filename
        ).add_to(m)
        
        # Add start marker (green)
        start_lat, start_lon = coords[0]
        folium.Marker(
            location=[start_lat, start_lon],
            popup=f"<b>Start:</b> {filename}",
            tooltip=f"Start: {filename}",
            icon=folium.Icon(color='green', icon='play', prefix='fa')
        ).add_to(m)
        
        # Add end marker (red)
        end_lat, end_lon = coords[-1]
        folium.Marker(
            location=[end_lat, end_lon],
            popup=f"<b>End:</b> {filename}",
            tooltip=f"End: {filename}",
            icon=folium.Icon(color='red', icon='stop', prefix='fa')
        ).add_to(m)
    
    # Fit bounds to all coordinates
    all_coords = df[['lat', 'lon']].values.tolist()
    if len(all_coords) > 1:
        m.fit_bounds(all_coords)
    
    return m
