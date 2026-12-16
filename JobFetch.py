import pyodbc
import requests
import re
import os
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
load_dotenv()

log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "job_fetch_log.txt")

def log_msg(msg):
    print(msg) 
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")


conn_string = (
    r"DRIVER={ODBC Driver 17 for SQL Server};"
    r"SERVER=DESKTOP-3QVKNHM\SQLEXPRESS;"
    r"DATABASE=RijuKunDB;"
    r"Trusted_Connection=yes;"
)

try:
    conn = pyodbc.connect(conn_string)
    cursor = conn.cursor()
    log_msg("Successfully connected to RijuKunDB.")
except Exception as e:
    log_msg(f"Database connection failed: {e}")
    exit()


table_creation_query = '''
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='Job_Listings' AND xtype='U')
CREATE TABLE Job_Listings (
    JobID VARCHAR(255) PRIMARY KEY,
    JobTitle NVARCHAR(255),
    Company NVARCHAR(255),
    JobLocation NVARCHAR(255),
    ExperienceRequired DECIMAL(4,1),
    PublishedDate DATETIME,
    JobURL NVARCHAR(1000)
)
'''
cursor.execute(table_creation_query)
conn.commit()

seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)

insert_query = '''
MERGE Job_Listings AS target
USING (SELECT ? AS JobID, ? AS JobTitle, ? AS Company, ? AS JobLocation, ? AS ExperienceRequired, ? AS PublishedDate, ? AS JobURL) AS source
ON target.JobID = source.JobID
WHEN NOT MATCHED THEN
    INSERT (JobID, JobTitle, Company, JobLocation, ExperienceRequired, PublishedDate, JobURL)
    VALUES (source.JobID, source.JobTitle, source.Company, source.JobLocation, source.ExperienceRequired, source.PublishedDate, source.JobURL);
'''

def extract_experience(description):
    if not description: return 0.0
    matches = re.findall(r'(\d+)(?:\+|-)?\s*(?:to\s*\d+\s*)?years?(?:\s*of)?\s*exp', description.lower())
    if matches:
        years = [float(m) for m in matches if m.isdigit()]
        if years: return max(years)
    return 0.0 

def parse_date(d_str):
    if isinstance(d_str, (int, float)): 
        return datetime.fromtimestamp(d_str, tz=timezone.utc)
    if not d_str: return None
    try: 
        dt = datetime.fromisoformat(str(d_str).replace('Z', '+00:00'))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError: 
        return None

def process_job(job_id, title, company, location, desc, pub_date, url, is_arbeitnow):
    # Filter A: Job must be from the last 7 days
    if not pub_date or pub_date < seven_days_ago: return 0
    if not title or not job_id: return 0
    
    # Filter B: Target Roles
    t_lower = title.lower()
    if not ('data analyst' in t_lower or any(k in t_lower for k in ['it ', 'data', 'developer', 'engineer', 'analyst', 'technology'])):
        return 0

    # Filter C: Strictly > 3 Years Experience
    exp = extract_experience(desc)
    if exp <= 3.0: return 0

    # Filter D: Visa Sponsorship
    if not is_arbeitnow:
        desc_lower = (desc or "").lower()
        if not any(kw in desc_lower for kw in ['visa sponsorship', 'sponsor visa', 'relocation support', 'visa support']):
            return 0

    # Filter E: Target Locations
    loc_lower = (location or "").lower()
    if not any(l in loc_lower for l in ['remote', 'germany', 'europe', 'eu', 'spain', 'uk', 'worldwide']):
        return 0

    try:
        cursor.execute(insert_query, (str(job_id)[:250], title[:250], company[:250], location[:250], exp, pub_date.strftime('%Y-%m-%d %H:%M:%S'), url[:999]))
        if cursor.rowcount > 0:
            log_msg(f"New Job Saved: {title} at {company} ({location})")
            return 1
    except Exception as e:
        log_msg(f"DB Error for {company}: {e}")
    return 0

new_jobs = 0

# 5. Fetch Arbeitnow Pipeline
try:
    req = requests.get("https://www.arbeitnow.com/api/job-board-api?visa_sponsorship=true", timeout=10)
    if req.status_code == 200:
        for job in req.json().get('data', []):
            loc = 'Remote' if job.get('remote') else job.get('location', 'Germany')
            new_jobs += process_job(job.get('slug'), job.get('title'), job.get('company_name'), loc, 
                                    job.get('description'), parse_date(job.get('created_at')), job.get('url'), True)
except Exception as e: log_msg(f"Arbeitnow Error: {e}")

# 6. Fetch Remotive Pipeline
try:
    req = requests.get("https://remotive.com/api/remote-jobs?category=data", timeout=10)
    if req.status_code == 200:
        for job in req.json().get('jobs', []):
            new_jobs += process_job(job.get('id'), job.get('title'), job.get('company_name'), 
                                    job.get('candidate_required_location', 'Remote'), job.get('description'), 
                                    parse_date(job.get('publication_date')), job.get('url'), False)
except Exception as e: log_msg(f"Remotive Error: {e}")

# 7. Fetch Himalayas Pipeline
try:
    req = requests.get("https://himalayas.app/jobs/api?limit=20", timeout=10)
    if req.status_code == 200:
        for job in req.json().get('jobs', []):
            pub_date_val = job.get('publishedAt') or job.get('pubDate') or job.get('createdAt')
            new_jobs += process_job(job.get('id', job.get('applicationLink')), job.get('title'), job.get('companyName'), 
                                    'Remote', job.get('description'), parse_date(pub_date_val), 
                                    job.get('applicationLink'), False)
except Exception as e: log_msg(f"Himalayas Error: {e}")

# 8. Fetch Apify Pipeline (Dynamic Unnamed Dataset Discovery)
try:
    apify_token = os.getenv("APIFY_TOKEN")
    headers = {
        "Authorization": f"Bearer {apify_token}"
    }
    
    # Use unnamed=1 parameter to find all your generated datasets
    list_datasets_url = "https://api.apify.com/v2/datasets?unnamed=1"
    datasets_req = requests.get(list_datasets_url, headers=headers, timeout=10)
    
    if datasets_req.status_code == 200:
        datasets_list = datasets_req.json().get('data', {}).get('items', [])
        
        if datasets_list:
            # Loop through the 5 most recent datasets
            for ds in datasets_list[:5]:
                dataset_id = ds.get('id')
                log_msg(f"Apify: Processing dataset ID ({dataset_id})")
                
                items_url = f"https://api.apify.com/v2/datasets/{dataset_id}/items"
                items_req = requests.get(items_url, headers=headers, timeout=15)
                
                if items_req.status_code == 200:
                    for job in items_req.json():
                        pub_date_val = job.get('postedAt') or job.get('date') or job.get('publishedAt')
                        new_jobs += process_job(job.get('id', job.get('url')), job.get('title', ''), job.get('companyName', 'Unknown'), 
                                                job.get('location', 'Remote'), job.get('description', ''), parse_date(pub_date_val), 
                                                job.get('url', ''), False)
                else:
                    log_msg(f"Apify Error: Failed to fetch items for {dataset_id}. Status {items_req.status_code}.")
        else:
            log_msg("Apify Warning: No datasets found in your account.")
    else:
        log_msg(f"Apify Error: Failed to list datasets. Status {datasets_req.status_code}. Details: {datasets_req.text}")

except Exception as e: 
    log_msg(f"Apify System Error: {e}")

conn.commit()
cursor.close()
conn.close()

log_msg(f"Extraction complete. Successfully added {new_jobs} brand new listings to RijuKunDB.")
