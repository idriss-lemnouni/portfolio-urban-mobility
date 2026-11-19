# Urban Mobility and Demand Forecasting

## Project overview

Forecast hourly departures at 12 Capital Bikeshare stations and surface variation across stations.

## Business problem and objectives

Rebalancing planners need a method that anticipates departure demand and quantifies errors around rush hours. The evaluation defines a simple reference, a fixed protocol and output a reader can inspect and reproduce.

## Dataset

Capital Bikeshare published trip history for April through June 2024. Stations are selected from April only. The station subset contains 124,215 eligible rides.

## Data source and license

Use the official file interface under the Capital Bikeshare Data License Agreement. The public analysis contains station-level aggregate diagnostics. Trip rows and identifiers stay local.

- [Capital Bikeshare system data](https://capitalbikeshare.com/system-data)
- [Capital Bikeshare Data License Agreement](https://capitalbikeshare.com/data-license-agreement)

## Architecture and technologies

Verified data snapshot → prepared observations → baseline and evaluation → aggregate outputs → offline interactive dashboard.

Python, scikit-learn, Machine Learning, Transport, Jupyter, JavaScript. The input URLs and content hashes are in [the source manifest](data/source-manifest.json). The [analysis notebook](notebooks/analysis.ipynb) independently reopens the verified inputs and displays the measured results.

## Exploratory analysis, models and evaluation

Read monthly archives in batches, construct a complete station-hour panel and calculate calendar and lagged features. Compare weekly naive counts, a weekday/hour profile and count-aware gradient boosting. Fit April–May and test June with lagged observations introduced only when available.

## Results

Poisson boosting reached MAE 2.18 departures per station-hour over 8,640 observations. The weekday profile scored 2.22 and the weekly naive baseline 2.78.

Detailed values are stored in [metrics.json](reports/metrics.json).

## Visualizations

![Departure geography](reports/figures/departure-geography.png)

![Featured station week](reports/figures/featured-station-week.png)

![Membership by station](reports/figures/membership-by-station.png)

![Rush hour errors](reports/figures/rush-hour-errors.png)

![Station error comparison](reports/figures/station-error-comparison.png)

![Weekly ridership heatmap](reports/figures/weekly-ridership-heatmap.png)

## Installation and reproducibility

Use Python 3.13 in a virtual environment and run the following commands from the project root. The first run downloads the pinned data over HTTPS and verifies SHA-256. Subsequent runs reuse verified files from `data/raw/`.

```powershell
python -m venv .venv
. .venv/Scripts/Activate.ps1
python -m pip install -r requirements.txt
python study.py
python -m pytest -q
python project_dashboard.py
python -c "import nbformat; from nbclient import NotebookClient; NotebookClient(nbformat.read('notebooks/analysis.ipynb', as_version=4), kernel_name='python3', timeout=180).execute()"
```

## Application demo

Open [the dashboard](dashboard.html) in a browser. Use the metric and available group controls to inspect evaluation results, expand the table for individual aggregates and download the selection as CSV.

![Dashboard in Microsoft Edge](reports/figures/dashboard.png)

## Limitations

Departures measure served demand. Dock capacity, weather forecasts and operator rebalancing interventions are unavailable in the model.

## Future improvements

Combine the panel with historical dock availability to distinguish excess demand and capacity constraints.
