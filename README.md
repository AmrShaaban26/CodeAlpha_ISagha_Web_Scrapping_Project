# 🏆 iSagha Egyptian Gold Prices Scraper & BI Pipeline

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![SQL Server](https://img.shields.io/badge/SQL_Server-CC2927?style=for-the-badge&logo=microsoftsqlserver&logoColor=white)
![Power BI](https://img.shields.io/badge/Power_BI-F2C811?style=for-the-badge&logo=powerbi&logoColor=black)
![Tkinter](https://img.shields.io/badge/Desktop_GUI-Tkinter-2C3E50?style=for-the-badge)

An end-to-end automated ETL pipeline and desktop application that extracts real-time Egyptian gold prices from **iSagha**, stores historical time-series records in both **UTF-8 CSV** and a **self-provisioning Microsoft SQL Server database**, and powers a 3-page **Power BI** financial analytics dashboard.

---

## 🏗️ End-to-End Architecture

```text
+-----------------------+      1. Scrape HTML      +-------------------------+
|  iSagha Live Market   | -----------------------> |   Python Desktop App    |
| (market.isagha.com)   |      (Requests/BS4)      | (Tkinter GUI + Threading)|
+-----------------------+                          +------------+------------+
                                                                |
                       +----------------------------------------+----------------------------------------+
                       | 2a. Atomic Append (UTF-8-SIG)                                                   | 2b. Auto-Provision & Insert
                       v                                                                                 v
           +-----------------------+      3. Backfill & Chronological Sync                   +-----------------------+
           |   gold_prices.csv     | ------------------------------------------------------> |   SQL Server (MSSQL)  |
           |  (Local Backup/Excel) |                                                         |  DB: GoldPrices       |
           +-----------------------+                                                         |  View: vw_GoldPrices  |
                                                                                             +-----------+-----------+
                                                                                                         |
                                                                                                         | 4. Power Query (M) Unpivot
                                                                                                         v
                                                                                             +-----------------------+
                                                                                             |   Power BI Dashboard  |
                                                                                             | Daily | Monthly | Year|
                                                                                             +-----------------------+
```

---

## ✨ Key Features

### 1. Desktop GUI & Dynamic Scheduling (`Tkinter` + `Threading`)
* **Custom Polling Window:** Configure any scraping interval in minutes (supports decimals like `0.5` for 30-second testing or `15` for production tracking) and update it live.
* **Non-Blocking UI:** Runs web scraping and database writes on a background worker thread with a live `MM:SS` countdown timer and timestamped activity log.
* **Atomic Graceful Shutdown:** Dedicated **Start**, **Stop**, and **Quit** controls ensure active HTTP requests, CSV writes, and SQL Server transactions finish completely before halting or closing.

### 2. Zero-Setup Environment & Self-Healing SQL Server
* **Automatic Environment Bootstrap:** Detects and switches into the project's virtual environment (`venv`) automatically and installs missing dependencies (`beautifulsoup4`, `requests`, `pyodbc`) on first run.
* **Self-Provisioning Database:** Automatically locates `localhost` or `localhost\SQLEXPRESS`, grants Windows folder permissions (`icacls`) to the SQL Server service account, and creates the `GoldPrices` database, `dbo.PricesHistory` table, and `dbo.vw_GoldPrices` view.
* **Stale Database & Chronological Sync:** Automatically detects unreachable database files if the project folder moves, backfills historical CSV records preceding the earliest database timestamp, and enforces ascending chronological storage via a Clustered Index (`IX_PricesHistory_DateTime`).

### 3. Multi-Timeframe Power BI Analytics
* **Star Schema Transformation:** Power Query (M) unpivots the 10 wide Arabic buy/sell columns (`عيار 14` through `عيار 24`) into a normalized fact table paired with a custom `DimDate` calendar table.
* **Custom DAX Measures:** Tracks Live Sell (`بيع`) and Buy (`شراء`) rates, Dealer Spread (EGP), Intraday High/Low/Average, and Month-over-Month / Year-over-Year percentage changes.
* **3-Page Report Design:** Dedicated **Daily Intraday**, **Monthly Volatility**, and **Yearly Purity Comparison** views styled with a custom Navy (`#1A2E6D`) & Metallic Gold (`#F2A900`) theme.

---

## 📊 Tracked Gold Purities

| Arabic Label | English Equivalent | Metrics Captured |
| :--- | :--- | :--- |
| **عيار 14** | 14K Gold (per gram) | Sell (`بيع`) & Buy (`شراء`) in EGP |
| **عيار 18** | 18K Gold (per gram) | Sell (`بيع`) & Buy (`شراء`) in EGP |
| **عيار 21** | 21K Gold (per gram) | Sell (`بيع`) & Buy (`شراء`) in EGP |
| **عيار 22** | 22K Gold (per gram) | Sell (`بيع`) & Buy (`شراء`) in EGP |
| **عيار 24** | 24K Gold (per gram) | Sell (`بيع`) & Buy (`شراء`) in EGP |

---

## 🚀 Getting Started

### Prerequisites
* **Python 3.10+**
* **Microsoft SQL Server** (Standard or Express) + **ODBC Driver 17 for SQL Server**
* **Power BI Desktop** *(optional, for opening the analytics dashboard)*

### Running from Source
1. Clone the repository:
   ```bash
   git clone https://github.com/<your-username>/CodeAlpha_ISagha_Web_Scrapping_Project.git
   cd CodeAlpha_ISagha_Web_Scrapping_Project
   ```
2. Run the application (the script automatically handles `venv` activation and package installation):
   ```bash
   python main.py
   ```
3. Set your desired scraping interval in the GUI window and click **Start**.

### Building a Standalone Windows Executable (`.exe`)
```bash
pip install pyinstaller
python -m PyInstaller --onefile --windowed --hidden-import=pyodbc --name "GoldPricesScraper" main.py
```

---

## 📁 Project Structure

```text
CodeAlpha_ISagha_Web_Scrapping_Project/
├── main.py               # Main GUI application, web scraper, and SQL Server ETL logic
├── gold_theme.json       # Custom Navy & Gold Power BI JSON theme
├── requirements.txt      # Python dependencies
├── .gitignore            # Excludes venv, build artifacts, and local database files
├── README.md             # Project documentation
└── data/                 # Auto-generated local SQL Server .mdf / .ldf files (ignored by Git)
```
