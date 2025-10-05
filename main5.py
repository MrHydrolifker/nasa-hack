import tkinter as tk
from tkinter import messagebox
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
import subprocess, time, os

# ----------------- JS Code Template -----------------
JS_TEMPLATE = """
var admin2 = ee.FeatureCollection('FAO/GAUL_SIMPLIFIED_500m/2015/level2');
var district = admin2.filter(ee.Filter.eq('ADM2_NAME', '{district}'));
var geometry = district.geometry();

var beforeStart = '{before_start}';
var beforeEnd   = '{before_end}';
var afterStart  = '{after_start}';
var afterEnd    = '{after_end}';

var collection = ee.ImageCollection('COPERNICUS/S1_GRD')
  .filter(ee.Filter.eq('instrumentMode', 'IW'))
  .filter(ee.Filter.listContains('transmitterReceiverPolarisation', 'VH'))
  .filter(ee.Filter.eq('orbitProperties_pass', 'DESCENDING'))
  .filter(ee.Filter.eq('resolution_meters', 10))
  .filter(ee.Filter.bounds(geometry))
  .select('VH');

var beforeCollection = collection.filter(ee.Filter.date(beforeStart, beforeEnd));
var afterCollection  = collection.filter(ee.Filter.date(afterStart, afterEnd));

var before = beforeCollection.mosaic().clip(geometry);
var after  = afterCollection.mosaic().clip(geometry);

var difference = after.divide(before);
var diffThreshold = 1.25;
var flooded = difference.gt(diffThreshold).rename('water').selfMask();

Map.centerObject(geometry);
Map.addLayer(flooded, {{min:0, max:1, palette:['red']}}, 'Flooded Areas');

var stats = flooded.multiply(ee.Image.pixelArea()).reduceRegion({{
  reducer: ee.Reducer.sum(),
  geometry: geometry,
  scale: 10,
  maxPixels: 1e10
}});
print('Flooded Area (km2)', ee.Number(stats.get('water')).divide(1000000));
"""

driver = None  # Global Selenium instance

# ----------------- Step 1: Launch Chrome in Debug Mode -----------------
def launch_chrome():
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    user_data_dir = "C:/ChromeDebug"

    # Start Chrome in remote debugging mode
    subprocess.Popen([
        chrome_path,
        f'--remote-debugging-port=9222',
        f'--user-data-dir={user_data_dir}'
    ])
    time.sleep(3)  # Wait for Chrome to start

# ----------------- Step 2: Setup Selenium Driver -----------------
def setup_selenium():
    global driver
    chrome_options = Options()
    chrome_options.add_experimental_option("debuggerAddress", "127.0.0.1:9222")
    driver = webdriver.Chrome(options=chrome_options)

# ----------------- Step 3: Login to GEE -----------------
def login_to_gee():
    driver.get("https://code.earthengine.google.com/")
    messagebox.showinfo("Login", "Please log in to GEE in the opened browser. Click OK after you finish login.")

# ----------------- Step 4: Inject JS After Login -----------------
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

    time.sleep(5)  # Wait for editor to load

    try:
        editor = driver.find_element(By.CSS_SELECTOR, ".ace_text-input")
        editor.click()
        editor.send_keys(js_code)
        time.sleep(1)

        run_button = driver.find_element(By.CSS_SELECTOR, "[title='Run']")
        run_button.click()

        messagebox.showinfo("Success", "Flood detection script injected and running!")
    except Exception as e:
        messagebox.showerror("Error", f"Failed to inject script: {e}")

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
