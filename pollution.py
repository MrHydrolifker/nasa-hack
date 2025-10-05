import tkinter as tk
from tkinter import messagebox
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import subprocess, time

# ----------------- JS Code Template -----------------
JS_TEMPLATE = r"""// Nitrogen Dioxide (NO₂) Pollution Monitoring Using Sentinel-5P in Google Earth Engine

// 1. Define the Study Area using District Name
var roi = ee.FeatureCollection("FAO/GAUL/2015/level2")
            .filter(ee.Filter.eq('ADM0_NAME', 'India'))
            .filter(ee.Filter.eq('ADM2_NAME', '{district}'));

Map.centerObject(roi, 8);
Map.addLayer(roi, {{}}, 'Selected District');  // <-- double curly braces

// 2. Load and Process Nitrogen Dioxide (NO₂) Data
var startYear = '2019';
var endYear = '2024';

var no2Collection = ee.ImageCollection('COPERNICUS/S5P/NRTI/L3_NO2')
  .select('NO2_column_number_density')
  .filterDate(startYear, endYear)
  .filterBounds(roi);

var yearsList = ee.List.sequence(ee.Number.parse(startYear), ee.Number.parse(endYear).subtract(1));
var monthsList = ee.List.sequence(1, 12);

var monthlyNO2 = ee.ImageCollection(yearsList.map(function(year) {{
  return monthsList.map(function(month) {{
    var monthlyImage = no2Collection
      .filter(ee.Filter.calendarRange(year, year, 'year'))
      .filter(ee.Filter.calendarRange(month, month, 'month'))
      .mean();
    var timestamp = ee.Date.fromYMD(year, month, 1);
    return monthlyImage.set('system:time_start', timestamp.millis());
  }});
}}).flatten());

var no2Vis = {{min: 0, max: 0.0002, palette: ['blue', 'yellow', 'red']}};
Map.addLayer(monthlyNO2.mean().clip(roi), no2Vis, 'Average NO₂ Concentration');

print(
  ui.Chart.image.series({{
    imageCollection: monthlyNO2,
    region: roi,
    reducer: ee.Reducer.mean(),
    scale: 7000,
    xProperty: 'system:time_start'
  }}).setOptions({{
    title: 'Monthly NO₂ Levels (2019-2024)',
    vAxis: {{title: 'NO₂ Concentration (mol/m²)'}},
    hAxis: {{title: 'Year'}},
    series: {{0: {{color: 'red'}}}},
    pointSize: 4
  }})
);

var no2_2020 = monthlyNO2.filterDate('2020-01-01', '2020-12-31').mean();
Map.addLayer(no2_2020.clip(roi), no2Vis, 'NO₂ - 2020');

Export.image.toDrive({{
  image: no2_2020.clip(roi),
  description: 'NO2_2020_Mean',
  scale: 1000,
  region: roi,
  maxPixels: 1e13,
  folder: 'NO2_Analysis',
  crs: 'EPSG:4326'
}});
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

# ----------------- Step 4: Inject JS -----------------
def inject_js():
    district = district_entry.get().strip()
    if not district:
        messagebox.showerror("Error", "District name is required")
        return

    js_code = JS_TEMPLATE.format(district=district)

    try:
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.CLASS_NAME, "ace_editor"))
        )
        time.sleep(2)

        driver.execute_script(f"""
            var editor = ace.edit(document.querySelector('.ace_editor'));
            editor.setValue(`{js_code}`);
            editor.clearSelection();
        """)

        time.sleep(1)

        run_button = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.XPATH, "//button[contains(., 'Run')]"))
        )
        run_button.click()

        messagebox.showinfo("Success", "NO₂ script injected and running!")
    except Exception as e:
        messagebox.showerror("Error", f"Injection failed: {e}")

# ----------------- Main GUI -----------------
def run_automation():
    launch_chrome()
    setup_selenium()
    login_to_gee()
    inject_js()

root = tk.Tk()
root.title("GEE NO₂ Automation")

tk.Label(root, text="District Name").grid(row=0, column=0)
district_entry = tk.Entry(root, width=25)
district_entry.grid(row=0, column=1)

tk.Button(root, text="Run Automation", command=run_automation).grid(row=1, columnspan=2, pady=10)

root.mainloop()
