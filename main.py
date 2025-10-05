import tkinter as tk
from tkinter import messagebox
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import subprocess, time, os

# ----------------- JS Code Template -----------------

JS_TEMPLATE = r"""
// Perform Flood Detection using Sentinel-1 SAR Imagery & Calculate Area in Google Earth Engine

// Study Area - Chennai

// 1. Importing and Setting Up Data
var admin2 = ee.FeatureCollection('FAO/GAUL_SIMPLIFIED_500m/2015/level2');
var hydrosheds = ee.Image('WWF/HydroSHEDS/03VFDEM');
var gsw = ee.Image('JRC/GSW1_3/GlobalSurfaceWater');

var beforeStart = '{before_start}';
var beforeEnd   = '{before_end}';
var afterStart  = '{after_start}';
var afterEnd    = '{after_end}';

var gurdaspur = admin2.filter(ee.Filter.eq('ADM2_NAME', 'Gurdaspur'));
var geometry = gurdaspur.geometry();
Map.addLayer(geometry, {{color: 'grey'}}, 'Gurdaspur District');

// 4. Filtering Sentinel-1 SAR Data
var collection = ee.ImageCollection('COPERNICUS/S1_GRD')
  .filter(ee.Filter.eq('instrumentMode', 'IW'))
  .filter(ee.Filter.listContains('transmitterReceiverPolarisation', 'VH'))
  .filter(ee.Filter.eq('orbitProperties_pass', 'DESCENDING'))
  .filter(ee.Filter.eq('resolution_meters', 10))
  .filter(ee.Filter.bounds(geometry))
  .select('VH');

// 5. Splitting Data into Before and After Collections
var beforeCollection = collection.filter(ee.Filter.date(beforeStart, beforeEnd));
var afterCollection = collection.filter(ee.Filter.date(afterStart, afterEnd));

// 6. Processing the Images
var before = beforeCollection.mosaic().clip(geometry);
var after = afterCollection.mosaic().clip(geometry);

// 7. Speckle Filtering and Calculating Differences
var beforeFiltered = ee.Image(toDB(RefinedLee(toNatural(before))));
var afterFiltered = ee.Image(toDB(RefinedLee(toNatural(after))));

// 8. Calculating Differences
var difference = afterFiltered.divide(beforeFiltered);

// 5. Flood Detection
var diffThreshold = 1.25;
var flooded = difference.gt(diffThreshold).rename('water').selfMask();

// 6. Visualize Layers
Map.centerObject(geometry, 10);
Map.addLayer(before, {{min: -25, max: 0}}, 'Before Floods');
Map.addLayer(after, {{min: -25, max: 0}}, 'After Floods');
Map.addLayer(beforeFiltered, {{min: -25, max: 0}}, 'Before Filtered');
Map.addLayer(afterFiltered, {{min: -25, max: 0}}, 'After Filtered');
Map.addLayer(flooded, {{min: 0, max: 1, palette: ['blue']}}, 'Initial Flood Area');

// 7. Mask Out Permanent/Semi-permanent Water
var permanentWater = gsw.select('seasonality').gte(5).clip(geometry);
var permanentWaterMask = permanentWater.unmask(0).not();
var flooded = flooded.updateMask(permanentWaterMask);

// 8. Mask Out Areas with More Than 5 Percent Slope
var slopeThreshold = 5;
var terrain = ee.Algorithms.Terrain(hydrosheds);
var slope = terrain.select('slope');
var steepAreas = slope.gt(slopeThreshold);
var slopeMask = steepAreas.not();
var flooded = flooded.updateMask(slopeMask);

// 9. Remove Isolated Pixels
var connectedPixelThreshold = 8;
var connections = flooded.connectedPixelCount(25);
var disconnectedAreas = connections.lt(connectedPixelThreshold);
var disconnectedAreasMask = disconnectedAreas.not();
var flooded = flooded.updateMask(disconnectedAreasMask);

// 10. Final Visualization
Map.addLayer(flooded, {{min: 0, max: 1, palette: ['red']}}, 'Flooded Areas');

// 11. Calculate Affected Area
print('Total District Area (km2)', geometry.area().divide(1000000));

var stats = flooded.multiply(ee.Image.pixelArea()).reduceRegion({{
  reducer: ee.Reducer.sum(),
  geometry: geometry,
  scale: 10,
  maxPixels: 1e10,
  tileScale: 16
}});
print('Flooded Area (km2)', ee.Number(stats.get('water')).divide(1000000));

// 12. Speckle Filtering Functions
function toNatural(img) {{
  return ee.Image(10.0).pow(img.select(0).divide(10.0));
}}

function toDB(img) {{
  return ee.Image(img).log10().multiply(10.0);
}}

function RefinedLee(img) {{
  var weights3 = ee.List.repeat(ee.List.repeat(1, 3), 3);
  var kernel3 = ee.Kernel.fixed(3, 3, weights3, 1, 1, false);
  var mean3 = img.reduceNeighborhood(ee.Reducer.mean(), kernel3);
  var variance3 = img.reduceNeighborhood(ee.Reducer.variance(), kernel3);

  var sample_weights = ee.List([
    [0, 0, 0, 0, 0, 0, 0],
    [0, 1, 0, 1, 0, 1, 0],
    [0, 0, 0, 0, 0, 0, 0],
    [0, 1, 0, 1, 0, 1, 0],
    [0, 0, 0, 0, 0, 0, 0],
    [0, 1, 0, 1, 0, 1, 0],
    [0, 0, 0, 0, 0, 0, 0]
  ]);
  var sample_kernel = ee.Kernel.fixed(7, 7, sample_weights, 3, 3, false);
  var sample_mean = mean3.neighborhoodToBands(sample_kernel);
  var sample_var = variance3.neighborhoodToBands(sample_kernel);

  var gradients = sample_mean.select(1).subtract(sample_mean.select(7)).abs();
  gradients = gradients.addBands(sample_mean.select(6).subtract(sample_mean.select(2)).abs());
  gradients = gradients.addBands(sample_mean.select(3).subtract(sample_mean.select(5)).abs());
  gradients = gradients.addBands(sample_mean.select(0).subtract(sample_mean.select(8)).abs());
  var max_gradient = gradients.reduce(ee.Reducer.max());
  var gradmask = gradients.eq(max_gradient);
  gradmask = gradmask.addBands(gradmask);

  var directions = sample_mean.select(1).subtract(sample_mean.select(4))
    .gt(sample_mean.select(4).subtract(sample_mean.select(7))).multiply(1);
  directions = directions.addBands(sample_mean.select(6).subtract(sample_mean.select(4))
    .gt(sample_mean.select(4).subtract(sample_mean.select(2))).multiply(2));
  directions = directions.addBands(sample_mean.select(3).subtract(sample_mean.select(4))
    .gt(sample_mean.select(4).subtract(sample_mean.select(5))).multiply(3));
  directions = directions.addBands(sample_mean.select(0).subtract(sample_mean.select(4))
    .gt(sample_mean.select(4).subtract(sample_mean.select(8))).multiply(4));
  directions = directions.addBands(directions.select(0).not().multiply(5));
  directions = directions.addBands(directions.select(1).not().multiply(6));
  directions = directions.addBands(directions.select(2).not().multiply(7));
  directions = directions.addBands(directions.select(3).not().multiply(8));
  directions = directions.updateMask(gradmask);
  directions = directions.reduce(ee.Reducer.sum());

  var sample_stats = sample_var.divide(sample_mean.multiply(sample_mean));
  var sigmaV = sample_stats.toArray().arraySort().arraySlice(0, 0, 5).arrayReduce(ee.Reducer.mean(), [0]);

  var rect_weights = ee.List.repeat(ee.List.repeat(0, 7), 3).cat(ee.List.repeat(ee.List.repeat(1, 7), 4));
  var diag_weights = ee.List([
    [1, 0, 0, 0, 0, 0, 0],
    [1, 1, 0, 0, 0, 0, 0],
    [1, 1, 1, 0, 0, 0, 0],
    [1, 1, 1, 1, 0, 0, 0],
    [1, 1, 1, 1, 1, 0, 0],
    [1, 1, 1, 1, 1, 1, 0],
    [1, 1, 1, 1, 1, 1, 1]
  ]);
  var rect_kernel = ee.Kernel.fixed(7, 7, rect_weights, 3, 3, false);
  var diag_kernel = ee.Kernel.fixed(7, 7, diag_weights, 3, 3, false);

  var dir_mean = img.reduceNeighborhood(ee.Reducer.mean(), rect_kernel).updateMask(directions.eq(1));
  var dir_var = img.reduceNeighborhood(ee.Reducer.variance(), rect_kernel).updateMask(directions.eq(1));

  dir_mean = dir_mean.addBands(img.reduceNeighborhood(ee.Reducer.mean(), diag_kernel).updateMask(directions.eq(2)));
  dir_var = dir_var.addBands(img.reduceNeighborhood(ee.Reducer.variance(), diag_kernel).updateMask(directions.eq(2)));

  for (var i = 1; i < 4; i++) {{
    dir_mean = dir_mean.addBands(img.reduceNeighborhood(ee.Reducer.mean(), rect_kernel.rotate(i)).updateMask(directions.eq(2 * i + 1)));
    dir_var = dir_var.addBands(img.reduceNeighborhood(ee.Reducer.variance(), rect_kernel.rotate(i)).updateMask(directions.eq(2 * i + 1)));
    dir_mean = dir_mean.addBands(img.reduceNeighborhood(ee.Reducer.mean(), diag_kernel.rotate(i)).updateMask(directions.eq(2 * i + 2)));
    dir_var = dir_var.addBands(img.reduceNeighborhood(ee.Reducer.variance(), diag_kernel.rotate(i)).updateMask(directions.eq(2 * i + 2)));
  }}

  dir_mean = dir_mean.reduce(ee.Reducer.sum());
  dir_var = dir_var.reduce(ee.Reducer.sum());

  var varX = dir_var.subtract(dir_mean.multiply(dir_mean).multiply(sigmaV)).divide(sigmaV.add(1.0));
  var b = varX.divide(dir_var);
  var result = dir_mean.add(b.multiply(img.subtract(dir_mean)));
  return(result.arrayFlatten([['sum']]));
}}
"""



driver = None

# ----------------- Step 1: Launch Chrome in Debug Mode -----------------
def launch_chrome():
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    user_data_dir = "C:/ChromeDebug"

    subprocess.Popen([
        chrome_path,
        "--remote-debugging-port=9222",
        f"--user-data-dir={user_data_dir}"
    ])
    time.sleep(3)

# ----------------- Step 2: Setup Selenium Driver -----------------
def setup_selenium():
    global driver
    chrome_options = Options()
    chrome_options.add_experimental_option("debuggerAddress", "127.0.0.1:9222")
    driver = webdriver.Chrome(options=chrome_options)

# ----------------- Step 3: Login to GEE -----------------
def login_to_gee():
    driver.get("https://code.earthengine.google.com/")
    messagebox.showinfo("Login", "Log in to GEE in the opened browser. Click OK after login.")

# ----------------- Step 4: Inject JS using Ace Editor API -----------------
def inject_js():
    district = district_entry.get()
    before_start = before_start_entry.get()
    before_end = before_end_entry.get()
    after_start = after_start_entry.get()
    after_end = after_end_entry.get()

    if not (district and before_start and before_end and after_start and after_end):
        messagebox.showerror("Error", "All fields are required")
        return

    js_code = JS_TEMPLATE.format(
        district=district,
        before_start=before_start,
        before_end=before_end,
        after_start=after_start,
        after_end=after_end
    )

    try:
        # Wait for Ace Editor to load
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.CLASS_NAME, "ace_editor"))
        )
        time.sleep(2)

        # Inject JS into editor
        driver.execute_script(f"""
            var editor = ace.edit(document.querySelector('.ace_editor'));
            editor.setValue(`{js_code}`);
            editor.clearSelection();
        """)

        time.sleep(1)

        # Wait for and click Run button
        run_button = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.XPATH, "//button[contains(., 'Run')]"))
        )
        run_button.click()

        messagebox.showinfo("Success", "Flood detection script injected and running!")
    except Exception as e:
        messagebox.showerror("Error", f"Injection failed: {e}")

# ----------------- Main GUI -----------------
def run_automation():
    launch_chrome()
    setup_selenium()
    login_to_gee()
    inject_js()

root = tk.Tk()
root.title("GEE Flood Detection Automation")

tk.Label(root, text="District Name").grid(row=0, column=0)
district_entry = tk.Entry(root, width=25)
district_entry.grid(row=0, column=1)

tk.Label(root, text="Before Start (YYYY-MM-DD)").grid(row=1, column=0)
before_start_entry = tk.Entry(root, width=25)
before_start_entry.grid(row=1, column=1)

tk.Label(root, text="Before End (YYYY-MM-DD)").grid(row=2, column=0)
before_end_entry = tk.Entry(root, width=25)
before_end_entry.grid(row=2, column=1)

tk.Label(root, text="After Start (YYYY-MM-DD)").grid(row=3, column=0)
after_start_entry = tk.Entry(root, width=25)
after_start_entry.grid(row=3, column=1)

tk.Label(root, text="After End (YYYY-MM-DD)").grid(row=4, column=0)
after_end_entry = tk.Entry(root, width=25)
after_end_entry.grid(row=4, column=1)

tk.Button(root, text="Run Full Automation", command=run_automation).grid(row=5, columnspan=2, pady=10)

root.mainloop()
