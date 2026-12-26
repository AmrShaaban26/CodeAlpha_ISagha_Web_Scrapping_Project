import csv
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, scrolledtext

def bootstrap_environment():
    # Skip environment setup if already running as a compiled PyInstaller .exe
    if getattr(sys, "frozen", False):
        return

    # 1. Ensure the script runs using the venv's Python executable
    if sys.prefix == sys.base_prefix:
        current_dir = Path(__file__).resolve().parent
        venv_dir = None

        # Detect if this script is inside CodeAlpha_ISagha_Web_Scrapping_Project (or any venv)
        for folder in [current_dir, *current_dir.parents]:
            if (folder / "pyvenv.cfg").exists():
                venv_dir = folder
                break

        if venv_dir is not None:
            venv_python = (
                venv_dir / "Scripts" / "python.exe"
                if sys.platform == "win32"
                else venv_dir / "bin" / "python"
            )
            if venv_python.exists():
                result = subprocess.run([str(venv_python), *sys.argv])
                sys.exit(result.returncode)

    # 2. Check and install missing third-party packages inside the active venv
    required_packages = {
        "bs4": "beautifulsoup4",
        "pyodbc": "pyodbc",
        "requests": "requests",
    }

    for module_name, pip_name in required_packages.items():
        try:
            __import__(module_name)
        except ImportError:
            print(f"Installing missing library: {pip_name}...")
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", pip_name]
            )


bootstrap_environment()

# Now it is safe to import the third-party libraries
from bs4 import BeautifulSoup
import pyodbc
import requests

# Resolve the base directory dynamically (works both as a .py script and a PyInstaller .exe)
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

link = "https://market.isagha.com/prices"


# ==========================================
# DATABASE & SCRAPER FUNCTIONS
# ==========================================
def get_sql_connection(database_name="master"):
    servers_to_try = ["localhost", r"localhost\SQLEXPRESS", r".\SQLEXPRESS"]

    for server in servers_to_try:
        try:
            conn = pyodbc.connect(
                "DRIVER={ODBC Driver 17 for SQL Server};"
                f"SERVER={server};"
                f"DATABASE={database_name};"
                "Trusted_Connection=yes;",
                autocommit=True,
                timeout=3,
            )
            return conn
        except pyodbc.OperationalError:
            continue

    raise RuntimeError(
        "Could not connect to SQL Server. Make sure the SQL Server service is"
        " running."
    )


def grant_sql_folder_permission(cursor, folder_path, log_func=print):
    if sys.platform != "win32":
        return

    cursor.execute("""
        SELECT service_account
        FROM sys.dm_server_services
        WHERE servicename LIKE 'SQL Server (%'
    """)
    row = cursor.fetchone()

    if row and row[0]:
        service_account = row[0]
        cmd = [
            "icacls",
            str(folder_path),
            "/grant",
            f"{service_account}:(OI)(CI)F",
            "/T",
            "/Q",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            log_func(f"Granted folder permissions to {service_account}")
        else:
            log_func(
                f"Warning: Could not auto-grant permissions ({result.stderr.strip()})"
            )


def setup_gold_database(log_func=print):
    data_folder = BASE_DIR / "data"
    data_folder.mkdir(parents=True, exist_ok=True)

    mdf_path = data_folder / "GoldPrices_Data.mdf"
    ldf_path = data_folder / "GoldPrices_Log.ldf"

    master_conn = get_sql_connection("master")
    master_cursor = master_conn.cursor()

    master_cursor.execute(
        "SELECT database_id FROM sys.databases WHERE name = 'GoldPrices'"
    )
    db_exists = master_cursor.fetchone() is not None

    # Verify the existing database can actually be opened (in case old files were moved/deleted)
    if db_exists:
        try:
            test_conn = get_sql_connection("GoldPrices")
            test_conn.close()
        except Exception:
            log_func("Stale 'GoldPrices' database detected (old files missing). Recreating...")
            master_cursor.execute("DROP DATABASE GoldPrices;")
            db_exists = False

    if not db_exists:
        grant_sql_folder_permission(master_cursor, data_folder, log_func)

        create_db_sql = f"""
        CREATE DATABASE GoldPrices
        ON PRIMARY (NAME = 'GoldPrices_Data', FILENAME = '{mdf_path}')
        LOG ON (NAME = 'GoldPrices_Log', FILENAME = '{ldf_path}');
        """
        master_cursor.execute(create_db_sql)
        log_func(f"Database 'GoldPrices' created inside: {data_folder}")
    else:
        log_func("Database 'GoldPrices' already exists. Skipping creation.")

    master_cursor.close()
    master_conn.close()

    db_conn = get_sql_connection("GoldPrices")
    db_cursor = db_conn.cursor()

    db_cursor.execute("SELECT OBJECT_ID('dbo.PricesHistory', 'U')")
    if db_cursor.fetchone()[0] is None:
        create_table_sql = """
        CREATE TABLE dbo.PricesHistory (
            [Date] DATE NOT NULL,
            [Time] TIME(0) NOT NULL,
            [عيار 14 - بيع] DECIMAL(10, 2),
            [عيار 14 - شراء] DECIMAL(10, 2),
            [عيار 18 - بيع] DECIMAL(10, 2),
            [عيار 18 - شراء] DECIMAL(10, 2),
            [عيار 21 - بيع] DECIMAL(10, 2),
            [عيار 21 - شراء] DECIMAL(10, 2),
            [عيار 22 - بيع] DECIMAL(10, 2),
            [عيار 22 - شراء] DECIMAL(10, 2),
            [عيار 24 - بيع] DECIMAL(10, 2),
            [عيار 24 - شراء] DECIMAL(10, 2)
        );
        """
        db_cursor.execute(create_table_sql)
        log_func("Table 'PricesHistory' created successfully.")
    else:
        log_func("Table 'PricesHistory' already exists. Skipping creation.")

    db_cursor.execute("SELECT OBJECT_ID('dbo.vw_GoldPrices', 'V')")
    if db_cursor.fetchone()[0] is None:
        create_view_sql = """
        CREATE VIEW dbo.vw_GoldPrices AS
        SELECT
            [Date],
            [Time],
            [عيار 14 - بيع],
            [عيار 14 - شراء],
            [عيار 18 - بيع],
            [عيار 18 - شراء],
            [عيار 21 - بيع],
            [عيار 21 - شراء],
            [عيار 22 - بيع],
            [عيار 22 - شراء],
            [عيار 24 - بيع],
            [عيار 24 - شراء]
        FROM dbo.PricesHistory;
        """
        db_cursor.execute(create_view_sql)
        log_func("View 'vw_GoldPrices' created successfully.")
    else:
        log_func("View 'vw_GoldPrices' already exists. Skipping creation.")

    db_cursor.close()
    db_conn.close()


def getting_the_html(json_filename="isagha.json"):
    json_path = BASE_DIR / json_filename
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            " (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }
    page = requests.get(link, headers=headers)
    page.raise_for_status()

    soup = BeautifulSoup(page.text, "html.parser")
    with open(json_path, "w", encoding="utf-8") as file:
        json.dump({"html": str(soup)}, file, ensure_ascii=False, indent=2)


def getting_the_info(filename="isagha.json"):
    json_path = BASE_DIR / filename
    with open(json_path, "r", encoding="utf-8") as file:
        raw_content = file.read()

    try:
        data = json.loads(raw_content)
        if isinstance(data, dict) and "html" in data:
            html_content = data["html"]
        elif isinstance(data, str):
            html_content = data
        else:
            html_content = str(data)
    except json.JSONDecodeError:
        html_content = raw_content

    soup = BeautifulSoup(html_content, "html.parser")
    table = soup.find("table", {"data-testid": "prices-table"})

    now = datetime.now()
    row_data = {
        "Date": now.strftime("%Y-%m-%d"),
        "Time": now.strftime("%H:%M:%S"),
    }

    if table:
        rows = table.find("tbody").find_all("tr")
        for row in rows[:-2]:
            cells = row.find_all("td")
            purity = cells[0].get_text(strip=True)
            sell_price = (
                cells[1]
                .find("span", {"data-testid": "price-figure"})
                .get_text(strip=True)
            )
            buy_price = (
                cells[3]
                .find("span", {"data-testid": "price-figure"})
                .get_text(strip=True)
            )

            row_data[f"{purity} - بيع"] = sell_price
            row_data[f"{purity} - شراء"] = buy_price

    return row_data


def writing_to_csv_file(
    row_data, csv_filename="gold_prices.csv", log_func=print
):
    csv_path = BASE_DIR / csv_filename
    file_exists = csv_path.is_file()
    fieldnames = list(row_data.keys())

    with open(
        csv_path, mode="a", newline="", encoding="utf-8-sig"
    ) as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)

        if not file_exists:
            writer.writeheader()

        writer.writerow(row_data)

    log_func(f"Appended row successfully to {csv_filename}!")


def insert_into_sql_server(row_data, log_func=print):
    conn = get_sql_connection("GoldPrices")
    cursor = conn.cursor()

    columns = [
        "Date",
        "Time",
        "عيار 14 - بيع",
        "عيار 14 - شراء",
        "عيار 18 - بيع",
        "عيار 18 - شراء",
        "عيار 21 - بيع",
        "عيار 21 - شراء",
        "عيار 22 - بيع",
        "عيار 22 - شراء",
        "عيار 24 - بيع",
        "عيار 24 - شراء",
    ]

    sql_columns = ", ".join(f"[{col}]" for col in columns)
    placeholders = ", ".join("?" for _ in columns)
    insert_sql = (
        f"INSERT INTO dbo.PricesHistory ({sql_columns}) VALUES ({placeholders})"
    )

    values = []
    for col in columns:
        val = row_data.get(col)
        if col not in ("Date", "Time") and val is not None:
            values.append(float(val))
        else:
            values.append(val)

    cursor.execute(insert_sql, values)
    log_func("Inserted row successfully into SQL Server!")

    cursor.close()
    conn.close()


def sync_csv_to_sql_server(csv_filename="gold_prices.csv", log_func=print):
    csv_path = BASE_DIR / csv_filename
    conn = get_sql_connection("GoldPrices")
    cursor = conn.cursor()

    columns = [
        "Date",
        "Time",
        "عيار 14 - بيع",
        "عيار 14 - شراء",
        "عيار 18 - بيع",
        "عيار 18 - شراء",
        "عيار 21 - بيع",
        "عيار 21 - شراء",
        "عيار 22 - بيع",
        "عيار 22 - شراء",
        "عيار 24 - بيع",
        "عيار 24 - شراء",
    ]
    sql_columns = ", ".join(f"[{col}]" for col in columns)

    if csv_path.is_file():
        with open(csv_path, mode="r", newline="", encoding="utf-8-sig") as file:
            csv_rows = list(csv.DictReader(file))

        if csv_rows:
            cursor.execute("""
                SELECT TOP 1 [Date], [Time]
                FROM dbo.PricesHistory
                ORDER BY [Date] ASC, [Time] ASC
            """)
            earliest_record = cursor.fetchone()

            earliest_dt = None
            if earliest_record and earliest_record[0] is not None:
                earliest_dt = datetime.combine(
                    earliest_record[0], earliest_record[1]
                )

            rows_to_insert = []
            for row in csv_rows:
                try:
                    row_dt = datetime.strptime(
                        f"{row['Date']} {row['Time']}", "%Y-%m-%d %H:%M:%S"
                    )
                    if earliest_dt is None or row_dt < earliest_dt:
                        rows_to_insert.append((row_dt, row))
                except (ValueError, KeyError):
                    continue

            rows_to_insert.sort(key=lambda item: item[0])

            if rows_to_insert:
                placeholders = ", ".join("?" for _ in columns)
                insert_sql = (
                    f"INSERT INTO dbo.PricesHistory ({sql_columns}) VALUES"
                    f" ({placeholders})"
                )

                for _, row in rows_to_insert:
                    values = []
                    for col in columns:
                        val = row.get(col)
                        if col not in ("Date", "Time") and val not in (
                            None,
                            "",
                        ):
                            values.append(float(val))
                        else:
                            values.append(val)
                    cursor.execute(insert_sql, values)

                log_func(
                    f"Synced {len(rows_to_insert)} historical row(s) from"
                    f" {csv_filename}!"
                )
            else:
                log_func(
                    "Database is already up to date with earlier CSV history."
                )

    cursor.execute(f"SELECT {sql_columns} FROM dbo.PricesHistory")
    db_rows = cursor.fetchall()

    is_sorted = True
    for i in range(len(db_rows) - 1):
        current_dt = datetime.combine(db_rows[i][0], db_rows[i][1])
        next_dt = datetime.combine(db_rows[i + 1][0], db_rows[i + 1][1])
        if current_dt > next_dt:
            is_sorted = False
            break

    if not is_sorted:
        log_func(
            "Out-of-order records detected. Reordering in ascending order..."
        )
        db_rows.sort(key=lambda r: (r[0], r[1]))

        cursor.execute("TRUNCATE TABLE dbo.PricesHistory;")

        placeholders = ", ".join("?" for _ in columns)
        insert_sql = (
            f"INSERT INTO dbo.PricesHistory ({sql_columns}) VALUES"
            f" ({placeholders})"
        )
        for r in db_rows:
            cursor.execute(insert_sql, list(r))

        log_func("Database records reordered in ascending order!")
    else:
        log_func("Database records are already in ascending order.")

    cursor.execute("""
        IF NOT EXISTS (
            SELECT 1 FROM sys.indexes
            WHERE name = 'IX_PricesHistory_DateTime'
              AND object_id = OBJECT_ID('dbo.PricesHistory')
        )
        BEGIN
            CREATE CLUSTERED INDEX IX_PricesHistory_DateTime
            ON dbo.PricesHistory ([Date] ASC, [Time] ASC);
        END
    """)

    cursor.close()
    conn.close()


# ==========================================
# DESKTOP GUI APPLICATION
# ==========================================
class GoldScraperApp:

    def __init__(self, root):
        self.root = root
        self.root.title("iSagha Gold Prices Scraper & SQL Sync")
        self.root.geometry("680x450")
        self.root.resizable(False, False)

        # State variables
        self.interval_seconds = 900  # Default: 15 minutes
        self.stop_event = threading.Event()
        self.quit_after_stop = False
        self.worker_thread = None
        self.db_initialized = False

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.quit_program)

        self.log("Ready. Set your interval in minutes and click 'Start' to begin.")

    def _build_ui(self):
        # Top Control Frame: Interval Input
        top_frame = tk.Frame(self.root, padx=15, pady=12)
        top_frame.pack(fill=tk.X)

        tk.Label(
            top_frame,
            text="Scraping Interval (Minutes):",
            font=("Segoe UI", 10, "bold"),
        ).pack(side=tk.LEFT)

        self.interval_var = tk.StringVar(value="15")
        self.interval_entry = tk.Entry(
            top_frame,
            textvariable=self.interval_var,
            width=10,
            font=("Segoe UI", 10),
        )
        self.interval_entry.pack(side=tk.LEFT, padx=(8, 8))

        self.update_btn = tk.Button(
            top_frame,
            text="Update Interval",
            command=self.update_interval,
            bg="#d4af37",
            fg="black",
            font=("Segoe UI", 9, "bold"),
            padx=10,
        )
        self.update_btn.pack(side=tk.LEFT)

        # Status & Countdown Bar
        status_frame = tk.Frame(self.root, padx=15, pady=5)
        status_frame.pack(fill=tk.X)

        self.status_label = tk.Label(
            status_frame,
            text="Status: Idle (Waiting to start)",
            font=("Segoe UI", 10),
            fg="#1a5276",
        )
        self.status_label.pack(side=tk.LEFT)

        self.countdown_label = tk.Label(
            status_frame,
            text="Next run in: --:--",
            font=("Segoe UI", 10, "bold"),
            fg="#117864",
        )
        self.countdown_label.pack(side=tk.RIGHT)

        # Action Buttons (Start, Stop, Quit)
        btn_frame = tk.Frame(self.root, padx=15, pady=8)
        btn_frame.pack(fill=tk.X)

        self.start_btn = tk.Button(
            btn_frame,
            text="Start",
            command=self.start_scraping,
            bg="#1e8449",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            width=15,
        )
        self.start_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.stop_btn = tk.Button(
            btn_frame,
            text="Stop",
            command=self.stop_scraping,
            bg="#d68910",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            width=15,
            state=tk.DISABLED,
        )
        self.stop_btn.pack(side=tk.LEFT)

        self.quit_btn = tk.Button(
            btn_frame,
            text="Quit",
            command=self.quit_program,
            bg="#c0392b",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            width=15,
        )
        self.quit_btn.pack(side=tk.RIGHT)

        # Activity Log Box
        log_frame = tk.Frame(self.root, padx=15, pady=8)
        log_frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            log_frame, text="Activity Log:", font=("Segoe UI", 9, "bold")
        ).pack(anchor=tk.W)

        self.log_box = scrolledtext.ScrolledText(
            log_frame,
            height=14,
            font=("Consolas", 9),
            state=tk.DISABLED,
            bg="#f8f9f9",
        )
        self.log_box.pack(fill=tk.BOTH, expand=True, pady=(4, 0))

    def log(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted = f"[{timestamp}] {message}\n"

        def append():
            if not self.root.winfo_exists():
                return
            self.log_box.config(state=tk.NORMAL)
            self.log_box.insert(tk.END, formatted)
            self.log_box.see(tk.END)
            self.log_box.config(state=tk.DISABLED)

        self.root.after(0, append)

    def set_status(self, text):
        def update():
            if self.root.winfo_exists():
                self.status_label.config(text=f"Status: {text}")

        self.root.after(0, update)

    def set_countdown(self, text):
        def update():
            if self.root.winfo_exists():
                self.countdown_label.config(text=text)

        self.root.after(0, update)

    def _apply_interval_input(self, show_log=True):
        try:
            minutes = float(self.interval_var.get().strip())
            if minutes <= 0:
                raise ValueError
            self.interval_seconds = max(1, int(minutes * 60))
            if show_log:
                self.log(
                    f"Interval set to {minutes} minute(s)"
                    f" ({self.interval_seconds} seconds)."
                )
            return True
        except ValueError:
            messagebox.showerror(
                "Invalid Input",
                "Please enter a positive number of minutes (e.g., 15 or 0.5).",
            )
            return False

    def update_interval(self):
        self._apply_interval_input(show_log=True)

    def start_scraping(self):
        if self.worker_thread is not None and self.worker_thread.is_alive():
            return

        if not self._apply_interval_input(show_log=True):
            return

        self.stop_event.clear()
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)

        self.worker_thread = threading.Thread(
            target=self._scraper_loop, daemon=False
        )
        self.worker_thread.start()

    def stop_scraping(self):
        if self.worker_thread is not None and self.worker_thread.is_alive():
            if not self.stop_event.is_set():
                self.stop_event.set()
                self.stop_btn.config(state=tk.DISABLED)
                self.set_status("Stopping safely (finishing current task)...")
                self.log(
                    "Stop requested. Waiting for any active CSV/DB write to finish..."
                )

    def quit_program(self):
        self.quit_after_stop = True
        if self.worker_thread is not None and self.worker_thread.is_alive():
            self.quit_btn.config(state=tk.DISABLED, text="Quitting...")
            self.stop_btn.config(state=tk.DISABLED)
            self.start_btn.config(state=tk.DISABLED)
            if not self.stop_event.is_set():
                self.stop_event.set()
                self.set_status("Quitting safely (finishing current task)...")
                self.log(
                    "Quit requested. Finishing active step safely before closing..."
                )
        else:
            self.root.destroy()

    def _on_worker_stopped(self):
        if not self.root.winfo_exists():
            return

        if self.quit_after_stop:
            self.root.destroy()
        else:
            self.start_btn.config(state=tk.NORMAL)
            self.stop_btn.config(state=tk.DISABLED)
            self.set_status("Stopped (Idle)")
            self.set_countdown("Next run in: --:--")
            self.log("Data gathering stopped safely. Ready to start again.")

    def _scraper_loop(self):
        try:
            if not self.db_initialized:
                self.set_status("Setting up SQL Server & syncing CSV...")
                setup_gold_database(log_func=self.log)
                sync_csv_to_sql_server(log_func=self.log)
                self.db_initialized = True
        except Exception as e:
            self.log(f"Startup Error: {e}")

        while not self.stop_event.is_set():
            try:
                self.set_status("Fetching live gold prices...")
                self.set_countdown("Next run in: Running...")
                getting_the_html()
                prices_row = getting_the_info()

                c21_sell = prices_row.get("عيار 21 - بيع", "N/A")
                c21_buy = prices_row.get("عيار 21 - شراء", "N/A")
                self.log(
                    f"Scraped -> عيار 21 | بيع: {c21_sell} | شراء: {c21_buy}"
                )

                writing_to_csv_file(prices_row, log_func=self.log)
                insert_into_sql_server(prices_row, log_func=self.log)

            except Exception as e:
                self.log(f"Error during scrape cycle: {e}")

            if self.stop_event.is_set():
                break

            self.set_status("Running (Waiting for next scheduled run)...")
            elapsed = 0

            while elapsed < self.interval_seconds and not self.stop_event.is_set():
                remaining = self.interval_seconds - elapsed
                mins, secs = divmod(remaining, 60)
                self.set_countdown(f"Next run in: {mins:02d}:{secs:02d}")
                time.sleep(1)
                elapsed += 1

        self.root.after(0, self._on_worker_stopped)


# ==========================================
# MAIN EXECUTION BLOCK
# ==========================================
if __name__ == "__main__":
    root = tk.Tk()
    app = GoldScraperApp(root)
    root.mainloop()
