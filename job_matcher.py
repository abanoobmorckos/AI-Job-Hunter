

import sqlite3
import json
import re
from bs4 import BeautifulSoup

DB_NAME = "jobs.db"
PROFILE_FILE = "candidate_profile.json"


# Skill names and their common aliases
SKILL_ALIASES = {
   "Artificial Intelligence": [
      "artificial intelligence"
   ],
   "AI Automation": [
       "ai automation",
       "ai workflow automation",
       "artificial intelligence automation"
   ],

    "Machine Learning": [
        "ml",
        "machine learning"
    ],
    "Deep Learning": [
        "deep learning",
        "neural networks",
        "neural network"
    ],
    "Computer Vision": [
        "computer vision",
        "image classification",
        "object detection",
        "image recognition"
    ],
    "Natural Language Processing": [
        "nlp",
        "natural language processing"
    ],
    "Python": [
        "python",
        "python programming"
    ],
    "SQL": [
        "sql",
        "structured query language"
    ],
    "TensorFlow": [
        "tensorflow",
        "tf"
    ],
    "Keras": [
        "keras"
    ],
    "Scikit-learn": [
        "scikit-learn",
        "sklearn"
    ],
    "Data Analysis": [
        "data analysis",
        "data analytics",
        "data analyst"
    ],
    "Pandas": [
        "pandas"
    ],
    "NumPy": [
        "numpy"
    ],
    "MySQL": [
        "mysql"
    ],
    "Java": [
        "java"
    ],
    "Matplotlib": [
        "matplotlib"
    ],
    "Seaborn": [
        "seaborn"
    ],
    "Plotly": [
        "plotly"
    ],
    "Git": [
        "git"
    ],
    "GitHub": [
        "github"
    ]
}



SKILL_WEIGHTS = {
    "Python": 3,
    "SQL": 3,
    "Machine Learning": 3,
    "Deep Learning": 3,
    "Data Analysis": 3,
    "Natural Language Processing": 2,
    "Computer Vision": 2,
    "TensorFlow": 2,
    "Keras": 2,
    "Scikit-learn": 2,
    "Pandas": 2,
    "NumPy": 2,
    "MySQL": 2,
    "Java": 1,
    "Matplotlib": 1,
    "Seaborn": 1,
    "Plotly": 1,
    "Git": 1,
    "GitHub": 1,
    "AI Automation": 3
}


def clean_html(html_text):
    if not html_text:
        return ""

    soup = BeautifulSoup(html_text, "html.parser")

    return soup.get_text(separator=" ", strip=True)


def extract_skills(text):
    text = (text or "").lower()

    found_skills = []

    for skill, aliases in SKILL_ALIASES.items():
        for alias in aliases:

            pattern = r"\b" + re.escape(alias.lower()) + r"\b"

            if re.search(pattern, text):
                found_skills.append(skill)
                break

    return found_skills

def load_candidate_profile():
    with open(PROFILE_FILE, "r", encoding="utf-8") as file:
        profile = json.load(file)

    return profile


def load_jobs():
    connection = sqlite3.connect(DB_NAME)
    connection.row_factory = sqlite3.Row

    jobs = connection.execute("""
        SELECT *
        FROM jobs
    """).fetchall()

    connection.close()

    return jobs






def main():
    profile = load_candidate_profile()
    jobs = load_jobs()

    print("Candidate:", profile["name"])
    print("Target Roles:", len(profile["target_roles"]))
    print("Skills:", len(profile["skills"]))
    print("Jobs Loaded:", len(jobs))
    print("Skill Categories:", len(SKILL_ALIASES))

    results = []

    for job in jobs:
        job_data = dict(job)

        result = score_job(profile, job_data)

        result["job_id"] = job["id"]
        result["title"] = job["title"]
        result["company"] = job["company"]
        result["location"] = job["location"]
        result["url"] = job["url"]

        results.append(result)

    results.sort(
        key=lambda item: item["total_score"],
        reverse=True
    )

    eligible_jobs = [
        job for job in results
        if job["status"] == "Eligible"
    ]

    print("\n" + "=" * 60)
    print("JOB MATCHING RESULTS")
    print("=" * 60)

    print("Total Evaluated:", len(results))
    print("Eligible Jobs:", len(eligible_jobs))
    print("Excluded Jobs:", len(results) - len(eligible_jobs))

    print("\nTOP 20 MATCHING JOBS")
    print("=" * 60)

    for job in eligible_jobs[:20]:
        print(f"\nScore: {job['total_score']}%")
        print("Title:", job["title"])
        print("Company:", job["company"])
        print("Location:", job["location"])
        print("Match:", job["match_level"])
        print("URL:", job["url"])
        print("-" * 60)






def match_skills(candidate_skills, job_skills):
    candidate_set = {skill.lower() for skill in candidate_skills}
    job_set = {skill.lower() for skill in job_skills}

    matched = candidate_set.intersection(job_set)

    return list(matched)






def calculate_skill_score(candidate_skills, job_skills):
    if not job_skills:
        return 0

    unique_job_skills = set(skill.lower() for skill in job_skills)
    matched = match_skills(candidate_skills, job_skills)

    weights = {
        skill.lower(): weight
        for skill, weight in SKILL_WEIGHTS.items()
    }

    total_weight = sum(
        weights.get(skill, 1)
        for skill in unique_job_skills
    )

    matched_weight = sum(
        weights.get(skill.lower(), 1)
        for skill in matched
    )

    if total_weight == 0:
        return 0

    return round((matched_weight / total_weight) * 100, 2)







def calculate_role_score(target_roles, job_title):
    title = re.sub(r"[^a-z0-9+# ]", " ", (job_title or "").lower())
    title = re.sub(r"\s+", " ", title).strip()

    role_patterns = {
        "junior data analyst": [
            "data analyst",
            "business data analyst",
            "reporting analyst",
            "bi analyst"
        ],
        "data analyst": [
            "data analyst",
            "business data analyst",
            "reporting analyst",
            "bi analyst"
        ],
        "junior python developer": [
            "python developer",
            "python programmer"
        ],
        "junior ai engineer": [
            "ai engineer",
            "artificial intelligence engineer"
        ],
        "junior machine learning engineer": [
            "machine learning engineer",
            "ml engineer"
        ],
        "ai automation developer": [
            "ai automation developer",
            "automation developer",
            "ai automation engineer"
        ]
        ,
        "ai trainer": [
            "ai trainer",
            "artificial intelligence trainer",
            "video annotation",
            "data annotator",
            "data annotation analyst",
            "data annotation"
        ]
    }  


    best_score = 0

    for role in target_roles:
        role_key = role.lower()

        patterns = role_patterns.get(role_key, [role_key])

        for pattern in patterns:
            if pattern in title:
                best_score = max(best_score, 100)

    return best_score




def calculate_seniority_score(job_title):
    title = (job_title or "").lower()
    title = re.sub(r"[^a-z0-9+# ]", " ", title)
    title = re.sub(r"\s+", " ", title).strip()

    senior_keywords = [
        "senior", "sr", "lead", "principal",
        "staff", "manager", "director",
        "head of", "chief", "team lead"
    ]

    junior_keywords = [
        "junior", "jr", "entry level",
        "graduate", "trainee", "intern",
        "internship", "fresh graduate"
    ]

    def has_word(word):
        return re.search(r"\b" + re.escape(word) + r"\b", title) is not None

    if any(has_word(word) for word in senior_keywords):
        return 0

    if any(has_word(word) for word in junior_keywords):
        return 100

    return 50




def calculate_location_score(location):
    location = (location or "").lower()

    # Direct Cyprus eligibility
    if "cyprus" in location:
        return 100

    # Worldwide opportunities
    if "worldwide" in location:
        return 100

    # European opportunities
    if "europe" in location:
        return 90

    # Egypt opportunities
    egypt_locations = [
        "egypt",
        "cairo",
        "giza",
        "new cairo",
        "alexandria"
    ]

    if any(place in location for place in egypt_locations):
        return 90

    # UAE opportunities
    uae_locations = [
        "uae",
        "united arab emirates",
        "dubai",
        "abu dhabi",
        "sharjah",
        "ajman"
    ]

    if any(place in location for place in uae_locations):
        return 90

    # Restricted countries
    restricted_locations = [
        "usa",
        "united states",
        "canada"
    ]

    if any(country in location for country in restricted_locations):
        return 0

    # Remote without country restrictions
    if "remote" in location:
        return 70

    return 30







def calculate_experience_score(text):
    text = (text or "").lower()

    # No experience required
    no_experience_terms = [
        "no experience required",
        "no prior experience",
        "no previous experience",
        "without experience",
        "entry level",
        "graduate position",
        "fresh graduate"
    ]

    if any(term in text for term in no_experience_terms):
        return 100

    # Extract required years of experience
    matches = re.findall(
        r'(\d+)\s*\+?\s*years?',
        text
    )

    if not matches:
        return 50

    years = max(int(year) for year in matches)

    if years <= 1:
        return 100
    elif years == 2:
        return 85
    elif years == 3:
        return 65
    elif years <= 5:
        return 30
    else:
        return 0




def score_job(profile, job):
    # Extract job description and skills
    description = clean_html(job["description"])

    job_skills = extract_skills(description)

    # Extract candidate skills
    candidate_skills = extract_skills(
        " ".join(profile["skills"])
    )

    # Calculate individual scores
    skill_score = calculate_skill_score(
        candidate_skills, job_skills
    )

    role_score = calculate_role_score(
        profile["target_roles"], job["title"]
    )

    seniority_score = calculate_seniority_score(
        job["title"]
    )

    location_score = calculate_location_score(
        job["location"]
    )

    experience_text = f"{job['title']} {description}"

    experience_score = calculate_experience_score(
        experience_text
    )

    # Exclude senior positions
    if seniority_score == 0:
       return {
         "total_score": 0,
         "status": "Excluded - Senior Position"
              }

    # Exclude unrelated roles
    if role_score < 40:
       return {
         "total_score": 0,
         "status": "Excluded - Unrelated Role"
              }

    # Exclude unavailable locations
        # Exclude unavailable locations
    if location_score == 0:
        return {
            "total_score": 0,
            "status": "Excluded - Location Restriction"
        }

    # Allow entry-level AI Trainer roles without matching technical skills
    is_entry_level_ai_trainer = (
        "ai trainer" in job["title"].lower()
        and experience_score == 100
    )

    # Exclude jobs with no matching skills unless they meet the exception
    if (
        skill_score == 0
        and not is_entry_level_ai_trainer
        and not (not description.strip() and role_score >= 80)
    ):
        return {
            "total_score": 0,
            "status": "Excluded - No Matching Skills"
        }

    # Exclude jobs requiring too much experience
    if experience_score == 0:
        return {
            "total_score": 0,
            "status": "Excluded - Experience Requirement"
        }
    # Calculate weighted score
    total_score = (
       skill_score * 0.35 +
       role_score * 0.25 +
       location_score * 0.15 +
       seniority_score * 0.10 +
       experience_score * 0.15
       )	
       # Classify job match
    if total_score >= 85:
        match_level = "Excellent Match"
    elif total_score >= 70:
        match_level = "Strong Match"
    elif total_score >= 55:
        match_level = "Possible Match"
    else:
        match_level = "Low Match"	
    return {
        "total_score": round(total_score, 2),
        "skill_score": skill_score,
        "role_score": role_score,
        "location_score": location_score,
        "seniority_score": seniority_score,
        "experience_score": experience_score,
        "matched_skills": match_skills(
            candidate_skills, job_skills
        ),
        "status": "Eligible",
        "match_level": match_level
    }

if __name__ == "__main__":
    main()
