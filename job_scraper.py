import requests

SIMULATED_JOBS = [
    {"title": "Python Backend Engineer", "company": "Razorpay", "emoji": "💳",
     "skills": ["python", "sql", "flask", "rest api"], "loc": "Bangalore", "type": "Full-time"},
    {"title": "Data Engineer", "company": "Flipkart", "emoji": "🛒",
     "skills": ["python", "sql", "spark", "airflow"], "loc": "Remote", "type": "Full-time"},
    {"title": "ML Engineer", "company": "Swiggy", "emoji": "🍕",
     "skills": ["python", "machine learning", "tensorflow", "docker"], "loc": "Hyderabad", "type": "Full-time"},
    {"title": "Frontend Developer", "company": "Zepto", "emoji": "⚡",
     "skills": ["react", "javascript", "html", "css"], "loc": "Mumbai", "type": "Contract"},
    {"title": "Full-Stack Developer", "company": "CRED", "emoji": "💳",
     "skills": ["python", "react", "sql", "docker"], "loc": "Remote", "type": "Full-time"},
    {"title": "DevOps Engineer", "company": "Groww", "emoji": "📈",
     "skills": ["docker", "kubernetes", "aws", "python"], "loc": "Pune", "type": "Full-time"},
    {"title": "Data Scientist", "company": "Meesho", "emoji": "🛍️",
     "skills": ["python", "machine learning", "sql", "statistics"], "loc": "Remote", "type": "Full-time"},
    {"title": "Cloud Engineer", "company": "PhonePe", "emoji": "📱",
     "skills": ["aws", "docker", "kubernetes", "python"], "loc": "Bangalore", "type": "Full-time"},
]

def scrape_remoteok(role):
    try:
        url = "https://remoteok.com/api"
        headers = {"User-Agent": "Mozilla/5.0 (compatible; ResumeForge/1.0)"}
        resp = requests.get(url, headers=headers, timeout=8)
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list):
            return None
        jobs = []
        role_lower = role.strip().casefold()
        for item in data:
            if not isinstance(item, dict):
                continue
            title = item.get("position")
            if not isinstance(title, str) or not title or role_lower not in title.casefold():
                continue
            tags = [t for t in (item.get("tags") or []) if isinstance(t, str)]
            jobs.append({
                "title": title,
                "company": item.get("company", "Unknown"),
                "emoji": "💼",
                "skills": tags,
                "loc": "Remote",
                "type": item.get("employment_type") or "Type unspecified",
            })
            if len(jobs) >= 7:
                break
        return jobs or None
    except (requests.RequestException, ValueError):
        return None

def match_skills(user_skills, job_skills):
    required = {skill.strip().casefold() for skill in job_skills or [] if skill.strip()}
    offered = {skill.strip().casefold() for skill in user_skills or [] if skill.strip()}
    return round(100 * len(required & offered) / len(required)) if required else 0


def get_jobs(role, source, user_skills):
    jobs_raw = None
    if source == "RemoteOK (live)":
        jobs_raw = scrape_remoteok(role)
    if not jobs_raw:
        source = "Simulated"
        role_lower = role.strip().casefold()
        relevant = [j for j in SIMULATED_JOBS if any(w in j["title"].lower() for w in role_lower.split())]
        jobs_raw = relevant if relevant else SIMULATED_JOBS[:]
        jobs_raw = jobs_raw[:8]
    result = []
    for j in jobs_raw:
        job = dict(j)
        job["source"] = source
        job["match"] = match_skills(user_skills, job.get("skills", []))
        result.append(job)
    result.sort(key=lambda x: x["match"], reverse=True)
    return result