# Job Fetcher

A Python ETL pipeline that automates daily job hunting for Data Analyst and IT roles. It pulls listings from four APIs, applies strict eligibility filters, and merges only brand-new listings into a local Microsoft SQL Server database.

## Key Features
* **Multi-API Ingestion:** Aggregates listings from **Arbeitnow**, **Remotive**, **Himalayas**, and dynamic **Apify** datasets (including unnamed storages).
* **Strict Filtering Engine:**
  * **Role Match:** Targets Data Analyst, Developer, Engineer, and IT positions.
  * **Experience:** Extracts experience requirements via Regex and filters for roles requiring **>3 years** of experience.
  * **Freshness:** Keeps only jobs posted within the **last 7 days** (UTC-normalized).
  * **Location & Visa:** Filters for Europe, Germany, UK, Spain, or Remote roles with visa sponsorship/relocation support.
* **Idempotent SQL Storage:** Uses `pyodbc` and a T-SQL `MERGE` statement to prevent duplicate entries across daily runs.
* **Hands-Off Automation:** Scheduled via Windows Task Scheduler (7:30 AM daily) with timestamped console and file logging (`job_fetch_log.txt`).

## Tech Stack
* **Language:** Python 3
* **Libraries:** `requests`, `pyodbc`, `python-dotenv`, `re`
* **Database:** Microsoft SQL Server (Express)
* **Automation:** Windows Task Scheduler

## Setup & Usage

1. **Clone the repository**
   ```bash
   git clone [https://github.com/RijuKun10-gif/job-fetcher.git](https://github.com/RijuKun10-gif/job-fetcher.git)
   cd job-fetcher
2. Install dependencies

Bash
pip install -r requirements.txt


3. Configure environment variables
Create a .env file in the root directory and add your Apify token:

Plaintext
APIFY_TOKEN=your_apify_api_token_here


4.Update SQL Server connection
Edit the conn_string in JobFetch.py to match your local SQL Server instance and database name.

5.Run the pipeline
Bash
python JobFetch.py

🔗 GitHub Repo: `[https://github.com/RijuKun10-gif/job-fetcher](https://github.com/RijuKun10-gif/job-fetcher)`
