# GPX Fuel App

A local Streamlit web application to estimate fuel costs for trips using GPX files. The app analyses your GPX route, calculates distance, and estimates fuel usage and cost based on your vehicle's consumption and current fuel prices. It supports manual fuel price override if automatic fetching fails. Default region is set to inland and petrol type to 95 ULP.

**Features:**
- Multi-route mapping with colour-coded paths
- Fuel cost estimation with auto-fetch from DMRE
- **Fuel stop strategy planning** with customizable intervals
- **Town name lookup** for fuel stops using OpenStreetMap
- Elevation profiles (when available)
- Speed analysis (when available)
- Per-day route analysis with downloadable stop plans

**Note:** Some GPX files may lack elevation or time data, which may limit certain calculations.

## Setup Instructions

1. **Create a virtual environment (recommended):**

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

2. **Install requirements:**

   ```bash
   pip install -r requirements.txt
   ```

3. **Run the app locally:**

   ```bash
   streamlit run app.py
   ```

The app runs locally only and does not upload your data anywhere.

## Fuel Stop Strategy

The app suggests fuel stops along your route at configurable intervals (default 220 km). You can:
- Adjust the target distance between stops (50–400 km)
- Enable/disable town name lookup (requires internet connection)
- Download CSV files with stop coordinates and town names for each day/ride

### How Town Naming Works

When enabled, the app uses **OpenStreetMap Nominatim** to perform reverse geocoding:
- Converts GPS coordinates (latitude/longitude) to nearby place names
- Prioritises cities, towns, villages, and hamlets for fuel stop locations
- **Requires internet connection** to query the Nominatim API
- Respects Nominatim's usage policy with proper User-Agent and rate limiting (1 second between requests)

### Caching Behaviour

To minimise network requests and improve performance:
- Results are cached locally in `geocode_cache.sqlite`
- Coordinates are rounded to 4 decimal places (~11 metre precision) for cache keys
- Once a location is looked up, subsequent requests use the cached result instantly
- Cache persists between app sessions
- No personal data is stored; only coordinates and place names

### Offline Usage

If you don't have internet or disable town naming:
- The app still generates fuel stop coordinates (latitude/longitude)
- You can copy these coordinates and paste them into Google Maps or other navigation apps
- Download the CSV file for offline reference during your trip
- All other features (distance, cost calculations, mapping) work without internet once the fuel price is fetched
