"""Rule-based skill detection, so matching works without an LLM or API keys."""
from __future__ import annotations

import re

# canonical skill -> extra spellings. Single letters / common words ("go", "r", "c") are only matched via aliases.
SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    # languages
    "python": (), "java": (), "javascript": ("js", "ecmascript"), "typescript": (),
    "go": ("golang",), "rust": (), "c++": ("cpp",), "c#": ("csharp", "c sharp"), ".net": ("dotnet", "asp.net"),
    "php": (), "ruby": (), "scala": (), "kotlin": (), "swift": (), "sql": (), "bash": ("shell scripting",),
    # web
    "react": ("reactjs", "react.js"), "angular": ("angularjs",), "vue": ("vuejs", "vue.js"),
    "nodejs": ("node.js", "node"), "express": ("expressjs", "express.js"), "django": (), "flask": (),
    "fastapi": (), "spring": ("spring boot",), "rails": ("ruby on rails",), "nextjs": ("next.js",),
    "html": ("html5",), "css": ("css3",), "tailwind": ("tailwindcss",), "rest": ("rest api", "restful", "rest apis"),
    "graphql": (), "microservices": ("microservice",),
    # data
    "pandas": (), "numpy": (), "spark": ("pyspark", "apache spark"), "kafka": ("apache kafka",),
    "airflow": ("apache airflow",), "dbt": (), "snowflake": (), "bigquery": (), "redshift": (),
    "databricks": (), "hadoop": (), "etl": ("elt",), "data modeling": ("data modelling",),
    "data warehouse": ("data warehousing",), "tableau": (), "power bi": ("powerbi",), "excel": (), "looker": (),
    # databases
    "postgresql": ("postgres",), "mysql": (), "mongodb": ("mongo",), "redis": (), "elasticsearch": (),
    "cassandra": (), "dynamodb": (), "nosql": (),
    # cloud / devops
    "aws": ("amazon web services",), "azure": (), "gcp": ("google cloud",), "docker": (),
    "kubernetes": ("k8s",), "terraform": (), "jenkins": (), "ci/cd": ("cicd", "ci cd"), "git": ("github", "gitlab"),
    "linux": (), "ansible": (), "github actions": (), "prometheus": (), "grafana": (),
    # ML / AI
    "machine learning": ("ml",), "deep learning": (), "pytorch": (), "tensorflow": (), "scikit-learn": ("sklearn",),
    "nlp": ("natural language processing",), "computer vision": (), "llm": ("llms", "large language models"),
    "generative ai": ("genai",), "mlflow": (), "statistics": ("statistical analysis",),
    # QA / process
    "selenium": (), "playwright": (), "cypress": (), "postman": (), "pytest": (), "jira": (),
    "test automation": ("automation testing", "automated testing"), "manual testing": (),
    "unit testing": ("unit tests",), "api testing": (), "agile": (), "scrum": (),
}

_AMBIGUOUS_CANONICAL = {"go"}  # plain word "go" is too common; only its aliases count

_ALIAS_TO_CANON: dict[str, str] = {}
for _canon, _aliases in SKILL_ALIASES.items():
    if _canon not in _AMBIGUOUS_CANONICAL:
        _ALIAS_TO_CANON[_canon] = _canon
    for _alias in _aliases:
        _ALIAS_TO_CANON[_alias] = _canon

# lookarounds keep "mysql" from matching "sql" and "javascript" from matching "java"
_PATTERN = re.compile(
    r"(?<![a-z0-9+#.])("
    + "|".join(re.escape(t) for t in sorted(_ALIAS_TO_CANON, key=len, reverse=True))
    + r")(?![a-z0-9+#])"
)


def canonical(skill: str) -> str:
    """Normalise a skill name (alias -> canonical; unknown skills are just lower-cased)."""
    key = skill.strip().lower()
    return _ALIAS_TO_CANON.get(key, key)


def extract_skills(text: str) -> set[str]:
    """Skills from the vocabulary mentioned in free text."""
    return {_ALIAS_TO_CANON[m] for m in _PATTERN.findall((text or "").lower())}
