import streamlit as st
import pandas as pd
import io
from streamlit_folium import st_folium
from gpx_utils import parse_gpx_bytes, extract_points, points_to_df, summarise_ride
from fuel_price import get_petrol_95_price_r_per_l
from charts import (
    make_map,
    chart_daily_distance_cost,
    chart_cumulative_distance,
    chart_optional_elevation,
    chart_optional_speed
)
from stop_strategy import compute_stop_points, add_place_names
from geocode import make_cached_geocoder
from map_view import make_folium_map

# Constants
GEOCODE_DB_PATH = "geocode_cache.sqlite"
GEOCODE_USER_AGENT = "GPX-Fuel-App/1.0 (Educational Project)"

# Page configuration
st.set_page_config(
    page_title="GPX Fuel + Route Analyzer",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.title("🏍️ GPX Fuel + Route Analyzer")

# Sidebar
st.sidebar.header("Settings")

uploaded_files = st.sidebar.file_uploader(
    "Upload GPX files",
    type=["gpx"],
    accept_multiple_files=True,
    help="Upload one or more GPX files to analyse"
)

consumption_l_per_100km = st.sidebar.number_input(
    "Fuel consumption (L/100km)",
    min_value=1.0,
    max_value=50.0,
    value=5.5,
    step=0.1,
    help="Your vehicle's fuel consumption"
)

region = st.sidebar.radio(
    "Region",
    options=["inland", "coastal"],
    index=0,
    help="Select your region for fuel pricing"
)

auto_fetch_price = st.sidebar.checkbox(
    "Auto-fetch 95 ULP price",
    value=True,
    help="Automatically fetch current petrol price from DMRE"
)

manual_price_r_per_l = st.sidebar.number_input(
    "Manual petrol price (R/L)",
    min_value=0.0,
    max_value=100.0,
    value=0.0,
    step=0.10,
    help="Manual override price (used if auto-fetch is off or fails)"
)

st.sidebar.markdown("---")
st.sidebar.subheader("⛽ Fuel Stop Strategy")

target_stop_interval_km = st.sidebar.slider(
    "Target distance between stops (km)",
    min_value=50,
    max_value=400,
    value=220,
    step=10,
    help="Recommended fuel stop interval"
)

enable_geocoding = st.sidebar.checkbox(
    "Try to name towns/stops (reverse geocode)",
    value=True,
    help="Use OpenStreetMap to find town names. Requires internet."
)

if enable_geocoding:
    st.sidebar.info("ℹ️ Town naming needs internet; otherwise coordinates only.")

st.sidebar.markdown("---")
st.sidebar.markdown("**Note:** Some GPX files may not have elevation or time data.")

# Main content
if not uploaded_files:
    st.info("👆 Upload one or more GPX files to get started.")
    st.markdown("""
    ### How it works
    1. Upload your GPX files from rides/trips
    2. Set your vehicle's fuel consumption
    3. Choose your region (inland/coastal)
    4. View route maps, costs, and analytics
    
    **Features:**
    - Multi-route mapping
    - Fuel cost estimation
    - Elevation profiles (if available)
    - Speed analysis (if available)
    - Cumulative distance tracking
    """)
    st.stop()

# Determine fuel price
price_r_per_l = None
price_source = None

if auto_fetch_price:
    with st.spinner(f"Fetching 95 ULP price for {region}..."):
        try:
            price_r_per_l, price_source = get_petrol_95_price_r_per_l(region)
            st.sidebar.success(f"✓ {price_source}: R{price_r_per_l:.2f}/L")
        except Exception as e:
            st.sidebar.warning(f"⚠️ Auto-fetch failed: {str(e)}")
            if manual_price_r_per_l > 0:
                price_r_per_l = manual_price_r_per_l
                price_source = "Manual"
                st.sidebar.info(f"Using manual price: R{price_r_per_l:.2f}/L")
            else:
                st.error("Auto-fetch failed and no manual price set. Please enter a manual price.")
                st.stop()
else:
    if manual_price_r_per_l > 0:
        price_r_per_l = manual_price_r_per_l
        price_source = "Manual"
        st.sidebar.info(f"Using manual price: R{price_r_per_l:.2f}/L")
    else:
        st.error("Auto-fetch is off and no manual price set. Please enter a manual price.")
        st.stop()

# Process GPX files
all_points_df = pd.DataFrame()
rides_list = []
per_day_data = []  # Store data for per-day accordions
has_route_only = False

with st.spinner(f"Processing {len(uploaded_files)} GPX file(s)..."):
    for idx, uploaded_file in enumerate(uploaded_files):
        try:
            # Parse GPX
            gpx_bytes = uploaded_file.read()
            gpx = parse_gpx_bytes(gpx_bytes)
            
            # Extract points
            points, gpx_kind = extract_points(gpx)
            
            if not points:
                st.warning(f"⚠️ {uploaded_file.name}: No trackpoints or routepoints found. Skipping.")
                continue
            
            # Convert to DataFrame
            points_df = points_to_df(points, uploaded_file.name)
            all_points_df = pd.concat([all_points_df, points_df], ignore_index=True)
            
            # Summarize ride
            summary = summarise_ride(points_df, uploaded_file.name, gpx_kind)
            summary['upload_index'] = idx
            
            # Calculate fuel and cost
            fuel_l = (summary['distance_km'] / 100.0) * consumption_l_per_100km
            cost_r = fuel_l * price_r_per_l
            cost_per_km = cost_r / summary['distance_km'] if summary['distance_km'] > 0 else 0.0
            
            summary['fuel_l'] = round(fuel_l, 2)
            summary['cost_r'] = round(cost_r, 2)
            summary['cost_per_km'] = round(cost_per_km, 2)
            
            rides_list.append(summary)
            
            # Store per-day data for accordion
            per_day_data.append({
                'filename': uploaded_file.name,
                'points_df': points_df,
                'summary': summary
            })
            
            if gpx_kind == 'ROUTE_ONLY':
                has_route_only = True
                
        except Exception as e:
            st.error(f"❌ Error processing {uploaded_file.name}: {str(e)}")

if not rides_list:
    st.error("No valid GPX files were processed.")
    st.stop()

rides_df = pd.DataFrame(rides_list)

# Show warnings
if has_route_only:
    st.warning("⚠️ One or more files contain route data only (not tracks). Distances and routes may be approximate.")

# Top metrics
st.markdown("### 📊 Summary")
col1, col2, col3, col4 = st.columns(4)

total_distance = rides_df['distance_km'].sum()
total_fuel = rides_df['fuel_l'].sum()
total_cost = rides_df['cost_r'].sum()
avg_cost_per_km = total_cost / total_distance if total_distance > 0 else 0.0

col1.metric("Total Distance", f"{total_distance:.1f} km")
col2.metric("Total Fuel", f"{total_fuel:.1f} L")
col3.metric("Total Cost", f"R{total_cost:.2f}")
col4.metric("Cost per km", f"R{avg_cost_per_km:.2f}/km")

st.markdown("---")

# Map
if len(all_points_df) > 0:
    st.markdown("### 🗺️ Route Map")
    try:
        folium_map = make_folium_map(all_points_df)
        st_folium(folium_map, width=None, height=500)
    except Exception as e:
        st.error(f"Error rendering map: {str(e)}")

st.markdown("---")

# Charts
col_left, col_right = st.columns(2)

with col_left:
    st.markdown("### 📈 Distance & Cost per Ride")
    try:
        fig_daily = chart_daily_distance_cost(rides_df)
        st.plotly_chart(fig_daily, use_container_width=True)
    except Exception as e:
        st.error(f"Error rendering chart: {str(e)}")

with col_right:
    st.markdown("### 📈 Cumulative Distance")
    try:
        fig_cumulative = chart_cumulative_distance(rides_df)
        st.plotly_chart(fig_cumulative, use_container_width=True)
    except Exception as e:
        st.error(f"Error rendering chart: {str(e)}")

st.markdown("---")

# Rides table
st.markdown("### 📋 Ride Details")
display_df = rides_df[[
    'filename', 'gpx_kind', 'distance_km', 'elev_gain_m',
    'moving_time_min', 'avg_speed_kmh', 'fuel_l', 'cost_r', 'cost_per_km'
]].copy()

# Format columns for display
display_df.columns = [
    'File', 'Type', 'Distance (km)', 'Elev Gain (m)',
    'Time (min)', 'Avg Speed (km/h)', 'Fuel (L)', 'Cost (R)', 'Cost/km (R)'
]

st.dataframe(display_df, use_container_width=True, hide_index=True)

st.markdown("---")

# Per-day accordion view with fuel stops
st.markdown("### 📍 Per-Day Route Analysis & Fuel Stops")

# Create geocoder based on toggle
if enable_geocoding:
    geocoder = make_cached_geocoder(GEOCODE_DB_PATH, GEOCODE_USER_AGENT)
else:
    geocoder = lambda lat, lon: None

for day_data in per_day_data:
    filename = day_data['filename']
    points_df = day_data['points_df']
    summary = day_data['summary']
    
    # Create expander with summary
    expander_label = f"**{filename}** — {summary['distance_km']:.1f} km — R{summary['cost_r']:,.0f}"
    
    with st.expander(expander_label):
        col_stats, col_map = st.columns([1, 1])
        
        with col_stats:
            st.markdown("**Day Stats:**")
            st.metric("Distance", f"{summary['distance_km']:.1f} km")
            st.metric("Fuel", f"{summary['fuel_l']:.1f} L")
            st.metric("Cost", f"R{summary['cost_r']:,.2f}")
            st.metric("Cost/km", f"R{summary['cost_per_km']:.2f}/km")
            
            st.write(f"**Type:** {summary['gpx_kind']}")
            
            if summary['has_elevation']:
                st.write(f"**Elevation gain:** {summary['elev_gain_m']:.0f} m")
            
            if summary['has_time'] and summary['moving_time_min'] is not None:
                st.write(f"**Time:** {summary['moving_time_min']:.1f} min")
                if summary['avg_speed_kmh'] is not None:
                    st.write(f"**Avg speed:** {summary['avg_speed_kmh']:.1f} km/h")
        
        with col_map:
            # Simple map for this day only
            try:
                single_day_map = make_folium_map(points_df, ride_name=filename)
                st_folium(single_day_map, width=None, height=300)
            except Exception as e:
                st.info("Map not available for this route.")
        
        st.markdown("---")
        
        # Compute fuel stops
        stops_df = compute_stop_points(points_df, target_stop_interval_km)
        
        if len(stops_df) > 0:
            st.markdown(f"**Suggested Fuel Stops** (every ~{target_stop_interval_km} km):")
            
            # Add place names
            stops_df = add_place_names(stops_df, geocoder)
            
            # If geocoding disabled, show coordinates instead of empty place names
            if not enable_geocoding:
                stops_df['place_name'] = stops_df.apply(
                    lambda row: f"{row['lat']:.4f}, {row['lon']:.4f}", 
                    axis=1
                )
            else:
                # Fill empty place names with coordinates
                stops_df['place_name'] = stops_df.apply(
                    lambda row: row['place_name'] if row['place_name'] else f"{row['lat']:.4f}, {row['lon']:.4f}",
                    axis=1
                )
            
            # Display stops table
            display_stops = stops_df[['stop_number', 'actual_km', 'lat', 'lon', 'place_name']].copy()
            display_stops.columns = ['Stop #', 'Distance (km)', 'Latitude', 'Longitude', 'Town/Place']
            
            st.dataframe(display_stops, use_container_width=True, hide_index=True)
            
            # Download button
            csv_buffer = io.StringIO()
            stops_df.to_csv(csv_buffer, index=False)
            csv_str = csv_buffer.getvalue()
            
            st.download_button(
                label=f"📥 Download stops for {filename}",
                data=csv_str,
                file_name=f"{filename}_fuel_stops.csv",
                mime="text/csv"
            )
        else:
            st.info(f"No fuel stops needed for this short route ({summary['distance_km']} km).")

st.markdown("---")

# Optional: Select a ride for detailed charts
st.markdown("### 🔍 Detailed Analysis")
selected_filename = st.selectbox(
    "Select a ride to view elevation and speed profiles:",
    options=rides_df['filename'].tolist(),
    help="Choose a ride to see detailed elevation and speed charts (if data is available)"
)

if selected_filename:
    selected_points_df = all_points_df[all_points_df['filename'] == selected_filename].reset_index(drop=True)
    
    col_elev, col_speed = st.columns(2)
    
    with col_elev:
        try:
            fig_elev = chart_optional_elevation(selected_points_df)
            st.plotly_chart(fig_elev, use_container_width=True)
        except Exception as e:
            st.error(f"Error rendering elevation chart: {str(e)}")
    
    with col_speed:
        try:
            fig_speed = chart_optional_speed(selected_points_df)
            st.plotly_chart(fig_speed, use_container_width=True)
        except Exception as e:
            st.error(f"Error rendering speed chart: {str(e)}")

st.markdown("---")
st.markdown("*Built with Streamlit · Data stays local*")

