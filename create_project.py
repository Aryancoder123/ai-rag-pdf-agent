from pathlib import Path

folders = [
    "app/core",
    "app/api",
    "app/rag",
    "app/services",
    "data",
    "templates",
    "static",
    "uploads"
]

files = [
    "app/main.py",
    "run.py",
    "sample_ingest_kb.py",
    ".env"
]

root = Path(".")

for folder in folders:
    (root/folder).mkdir(parents=True, exist_ok=True)

for file in files:
    (root/file).touch(exist_ok=True)

print("Project structure created successfully.")
