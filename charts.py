import pydeck as pdk
import plotly.graph_objects as go
import pandas as pd
import numpy as np


def make_map(points_df: pd.DataFrame) -> pdk.Deck:
    """
    Create a pydeck map with one PathLayer per filename.
    
    Args:
        points_df: DataFrame with columns: filename, lat, lon, dist_km
    
    Returns:
        pydeck.Deck object
    """
    # Group by filename to create separate paths
    paths_data = []
    colors = [
        [255, 0, 0],      # red
        [0, 128, 255],    # blue
        [0, 200, 0],      # green
        [255, 128, 0],    # orange
        [128, 0, 255],    # purple
        [255, 192, 0],    # yellow
    ]
    
    for idx, (filename, group) in enumerate(points_df.groupby('filename', sort=False)):
        path = [[row['lon'], row['lat']] for _, row in group.iterrows()]
        color = colors[idx % len(colors)]
        paths_data.append({
            'path': path,
            'name': filename,
            'color': color
        })
    
    # Calculate view state
    mean_lat = points_df['lat'].mean()
    mean_lon = points_df['lon'].mean()
    
    # Estimate zoom based on coordinate spread
    lat_range = points_df['lat'].max() - points_df['lat'].min()
    lon_range = points_df['lon'].max() - points_df['lon'].min()
    max_range = max(lat_range, lon_range)
    
    # Heuristic zoom calculation
    if max_range > 5:
        zoom = 6
    elif max_range > 1:
        zoom = 8
    elif max_range > 0.5:
        zoom = 10
    else:
        zoom = 12
    
    # Create deck
    layer = pdk.Layer(
        'PathLayer',
        data=paths_data,
        get_path='path',
        get_color='color',
        get_width=5,
        width_scale=1,
        width_min_pixels=2,
        pickable=True,
    )
    
    view_state = pdk.ViewState(
        latitude=mean_lat,
        longitude=mean_lon,
        zoom=zoom,
        pitch=0,
    )
    
    deck = pdk.Deck(
        layers=[layer],
        initial_view_state=view_state,
        tooltip={'text': '{name}'},
        map_style='mapbox://styles/mapbox/light-v9'
    )
    
    return deck


def chart_daily_distance_cost(rides_df: pd.DataFrame) -> go.Figure:
    """
    Create a grouped bar chart showing distance and cost per ride.
    
    Args:
        rides_df: DataFrame with columns: filename, distance_km, cost_r
    
    Returns:
        plotly Figure
    """
    fig = go.Figure()
    
    fig.add_trace(go.Bar(
        name='Distance (km)',
        x=rides_df['filename'],
        y=rides_df['distance_km'],
    ))
    
    fig.add_trace(go.Bar(
        name='Cost (R)',
        x=rides_df['filename'],
        y=rides_df['cost_r'],
    ))
    
    fig.update_layout(
        title='Distance and Cost per Ride',
        xaxis_title='Ride',
        yaxis_title='Value',
        barmode='group',
        height=400,
    )
    
    return fig


def chart_cumulative_distance(rides_df: pd.DataFrame) -> go.Figure:
    """
    Create a cumulative distance chart.
    
    Args:
        rides_df: DataFrame with columns: filename, distance_km, and optionally upload_index
    
    Returns:
        plotly Figure
    """
    # Sort by upload_index if available, otherwise by filename
    if 'upload_index' in rides_df.columns:
        sorted_df = rides_df.sort_values('upload_index').reset_index(drop=True)
    else:
        sorted_df = rides_df.sort_values('filename').reset_index(drop=True)
    
    cumulative_distance = sorted_df['distance_km'].cumsum()
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=list(range(1, len(sorted_df) + 1)),
        y=cumulative_distance,
        mode='lines+markers',
        name='Cumulative Distance',
        line=dict(width=2),
        marker=dict(size=8),
    ))
    
    fig.update_layout(
        title='Cumulative Distance',
        xaxis_title='Ride Number',
        yaxis_title='Cumulative Distance (km)',
        height=400,
    )
    
    return fig


def chart_optional_elevation(points_df: pd.DataFrame) -> go.Figure:
    """
    Create elevation profile if elevation data is available.
    
    Args:
        points_df: DataFrame with columns: dist_km, ele_m
    
    Returns:
        plotly Figure
    """
    fig = go.Figure()
    
    if 'ele_m' in points_df.columns and points_df['ele_m'].notna().any():
        # Filter out None values
        valid_df = points_df[points_df['ele_m'].notna()].copy()
        
        fig.add_trace(go.Scatter(
            x=valid_df['dist_km'],
            y=valid_df['ele_m'],
            mode='lines',
            name='Elevation',
            fill='tozeroy',
            line=dict(width=1),
        ))
        
        fig.update_layout(
            title='Elevation Profile',
            xaxis_title='Distance (km)',
            yaxis_title='Elevation (m)',
            height=400,
        )
    else:
        fig.update_layout(
            title='Elevation Data Not Available',
            height=300,
            annotations=[{
                'text': 'This GPX file does not contain elevation data',
                'xref': 'paper',
                'yref': 'paper',
                'x': 0.5,
                'y': 0.5,
                'showarrow': False,
                'font': {'size': 14},
            }]
        )
    
    return fig


def chart_optional_speed(points_df: pd.DataFrame) -> go.Figure:
    """
    Create speed profile if time data is available.
    
    Args:
        points_df: DataFrame with columns: dist_km, time
    
    Returns:
        plotly Figure
    """
    fig = go.Figure()
    
    if 'time' in points_df.columns and points_df['time'].notna().any():
        # Calculate speed between consecutive points
        speed_data = []
        
        for i in range(1, len(points_df)):
            if pd.notna(points_df.loc[i, 'time']) and pd.notna(points_df.loc[i-1, 'time']):
                delta_dist = points_df.loc[i, 'dist_km'] - points_df.loc[i-1, 'dist_km']
                delta_time = (points_df.loc[i, 'time'] - points_df.loc[i-1, 'time']).total_seconds() / 3600.0  # hours
                
                if delta_time > 0:
                    speed_kmh = delta_dist / delta_time
                    # Clip outliers above 250 km/h
                    if speed_kmh <= 250:
                        speed_data.append({
                            'dist_km': points_df.loc[i, 'dist_km'],
                            'speed_kmh': speed_kmh
                        })
        
        if speed_data:
            speed_df = pd.DataFrame(speed_data)
            
            fig.add_trace(go.Scatter(
                x=speed_df['dist_km'],
                y=speed_df['speed_kmh'],
                mode='lines',
                name='Speed',
                line=dict(width=1),
            ))
            
            fig.update_layout(
                title='Speed Profile',
                xaxis_title='Distance (km)',
                yaxis_title='Speed (km/h)',
                height=400,
            )
        else:
            fig.update_layout(
                title='Insufficient Time Data for Speed Calculation',
                height=300,
                annotations=[{
                    'text': 'Unable to calculate speed from available time data',
                    'xref': 'paper',
                    'yref': 'paper',
                    'x': 0.5,
                    'y': 0.5,
                    'showarrow': False,
                    'font': {'size': 14},
                }]
            )
    else:
        fig.update_layout(
            title='Time Data Not Available',
            height=300,
            annotations=[{
                'text': 'This GPX file does not contain time data',
                'xref': 'paper',
                'yref': 'paper',
                'x': 0.5,
                'y': 0.5,
                'showarrow': False,
                'font': {'size': 14},
            }]
        )
    
    return fig
