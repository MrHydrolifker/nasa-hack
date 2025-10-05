import tkinter as tk
from tkinter import messagebox
import ee
import traceback
import sys

# 🔹 Initialize Earth Engine
try:
    ee.Initialize(project='ee-ayushprasadmithlesh')
except Exception as e:
    print("EE Initialization failed, authenticating...")
    ee.Authenticate()
    ee.Initialize(project='ee-ayushprasadmithlesh')

# ----------------- Flood Detection Function -----------------
def run_flood_detection(district_name, before_start, before_end, after_start, after_end):
    print(f"\n[INFO] Running flood detection for {district_name}")
    print(f"Before: {before_start} → {before_end}, After: {after_start} → {after_end}")

    # Import administrative boundaries (district level)
    admin2 = ee.FeatureCollection('FAO/GAUL_SIMPLIFIED_500m/2015/level2')
    geometry = admin2.filter(ee.Filter.eq('ADM2_NAME', district_name)).geometry()

    # HydroSHEDS DEM and Global Surface Water
    hydrosheds = ee.Image('WWF/HydroSHEDS/03VFDEM')
    gsw = ee.Image('JRC/GSW1_4/GlobalSurfaceWater')   # ✅ updated (1_3 is deprecated)

    # Sentinel-1 Collection
    collection = (
        ee.ImageCollection('COPERNICUS/S1_GRD')
        .filter(ee.Filter.eq('instrumentMode', 'IW'))
        .filter(ee.Filter.listContains('transmitterReceiverPolarisation', 'VH'))
        .filter(ee.Filter.eq('orbitProperties_pass', 'DESCENDING'))
        .filter(ee.Filter.eq('resolution_meters', 10))
        .filter(ee.Filter.bounds(geometry))
        .select('VH')
    )

    beforeCollection = collection.filter(ee.Filter.date(before_start, before_end))
    afterCollection  = collection.filter(ee.Filter.date(after_start, after_end))

    before = beforeCollection.mosaic().clip(geometry)
    after  = afterCollection.mosaic().clip(geometry)

    # Difference (simple ratio approach)
    difference = after.divide(before)

    # Threshold for flood detection
    diffThreshold = 1.25
    flooded = difference.gt(diffThreshold).rename('water').selfMask()

    # Remove permanent water ✅
    permanentWater = gsw.select('seasonality').gte(5).clip(geometry)
    flooded = flooded.updateMask(permanentWater.eq(0))

    # Mask slope > 5%
    slope = ee.Algorithms.Terrain(hydrosheds).select('slope')
    flooded = flooded.updateMask(slope.lt(5))

    # Remove isolated pixels
    connections = flooded.connectedPixelCount(25)
    flooded = flooded.updateMask(connections.gte(8))

    # Calculate flooded area
    stats = flooded.multiply(ee.Image.pixelArea()).reduceRegion(
        reducer=ee.Reducer.sum(),
        geometry=geometry,
        scale=10,
        maxPixels=1e10,
        tileScale=16
    )

    total_area = geometry.area().divide(1e6).getInfo()
    flooded_area = ee.Number(stats.get('water')).divide(1e6).getInfo()

    print(f"[RESULT] Total Area: {total_area:.2f} km², Flooded Area: {flooded_area:.2f} km²")

    # --- Identify flooded places (ADM3 if available) ---
    try:
        level3 = ee.FeatureCollection('FAO/GAUL_SIMPLIFIED_500m/2015/level3') \
            .filterBounds(geometry) \
            .filter(ee.Filter.eq('ADM2_NAME', district_name))

        def compute_flood_area(feature):
            flooded_stats = flooded.multiply(ee.Image.pixelArea()).reduceRegion(
                reducer=ee.Reducer.sum(),
                geometry=feature.geometry(),
                scale=10,
                maxPixels=1e10
            )
            flooded_area = ee.Number(flooded_stats.get('water')).divide(1e6)
            return feature.set({'flooded_km2': flooded_area})

        flooded_places = level3.map(compute_flood_area)
        flooded_list = flooded_places.filter(ee.Filter.gt('flooded_km2', 0)).toList(50).getInfo()

        print("\n[INFO] Flooded Places Detected:")
        for f in flooded_list:
            name = f['properties'].get('ADM3_NAME', 'Unknown')
            flooded_area = f['properties'].get('flooded_km2', 0)
            centroid = ee.Geometry(f['geometry']).centroid().coordinates().getInfo()
            print(f" - {name}: {flooded_area:.2f} km² at {centroid}")

    except Exception as e:
        print("[WARN] ADM3-level data not available for this district.")

    return total_area, flooded_area


# ----------------- GUI Logic -----------------
def on_run():
    district = district_entry.get()
    before_start = before_start_entry.get()
    before_end = before_end_entry.get()
    after_start = after_start_entry.get()
    after_end = after_end_entry.get()

    if not (district and before_start and before_end and after_start and after_end):
        messagebox.showerror("Error", "All fields are required")
        print("[ERROR] Missing input fields.")
        return

    try:
        total_area, flooded_area = run_flood_detection(district, before_start, before_end, after_start, after_end)
        result_text = (
            f"District: {district}\n"
            f"Total Area: {total_area:.2f} km²\n"
            f"Flooded Area: {flooded_area:.2f} km²"
        )
        messagebox.showinfo("Result", result_text)
        print("[INFO] Success!\n" + result_text)
    except Exception as e:
        error_msg = traceback.format_exc()
        messagebox.showerror("Error", str(e))
        print("[ERROR] Exception occurred:\n" + error_msg, file=sys.stderr)


# ----------------- Tkinter GUI -----------------
if __name__ == "__main__":
    root = tk.Tk()
    root.title("Flood Detection - Sentinel-1 SAR")

    tk.Label(root, text="District Name").grid(row=0, column=0)
    district_entry = tk.Entry(root, width=25)
    district_entry.grid(row=0, column=1)

    tk.Label(root, text="Before Start Date (YYYY-MM-DD)").grid(row=1, column=0)
    before_start_entry = tk.Entry(root, width=25)
    before_start_entry.grid(row=1, column=1)

    tk.Label(root, text="Before End Date (YYYY-MM-DD)").grid(row=2, column=0)
    before_end_entry = tk.Entry(root, width=25)
    before_end_entry.grid(row=2, column=1)

    tk.Label(root, text="After Start Date (YYYY-MM-DD)").grid(row=3, column=0)
    after_start_entry = tk.Entry(root, width=25)
    after_start_entry.grid(row=3, column=1)

    tk.Label(root, text="After End Date (YYYY-MM-DD)").grid(row=4, column=0)
    after_end_entry = tk.Entry(root, width=25)
    after_end_entry.grid(row=4, column=1)

    tk.Button(root, text="Run Flood Detection", command=on_run).grid(row=5, columnspan=2, pady=10)

    print("[INFO] Flood Detection GUI started.")
    root.mainloop()
