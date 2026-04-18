# Contributing to DevHunt

First off, thank you for considering contributing to DevHunt! 🎉

## 🚀 Quick Ways to Contribute

### Add a New Job Scraper
This is the **#1 most impactful** contribution you can make. DevHunt's power comes from its scrapers.

1. Create a new file in `scrapers/` (e.g., `scrapers/myplatform.py`)
2. Inherit from `BaseScraper`:

```python
from .base import BaseScraper

class MyPlatformScraper(BaseScraper):
    name = "myplatform"

    async def scrape(self) -> list[dict]:
        data = await self.fetch_json("https://api.example.com/jobs")
        jobs = []
        for item in data:
            jobs.append({
                "source": "myplatform",
                "external_id": item["id"],
                "title": item["title"],
                "company": item.get("company", ""),
                "description": item.get("description", ""),
                "pay": "",
                "job_type": "Remote",
                "url": item["url"],
                "tags": ["myplatform"],
            })
        return jobs
```

3. Register it in `scrapers/__init__.py`:
```python
from .myplatform import MyPlatformScraper

ALL_SCRAPERS = [
    # ... existing scrapers
    MyPlatformScraper,
]
```

4. Add it to `database.py` `SOURCE_CATEGORY_MAP`:
```python
SOURCE_CATEGORY_MAP = {
    # ... existing
    "myplatform": "My Platform",
}
```

That's it! The pipeline will automatically pick it up.

---

## 🐛 Report a Bug

Open an issue with:
- What you expected to happen
- What actually happened
- Steps to reproduce
- Your Python version and OS

## 💡 Feature Requests

Open an issue describing:
- The problem you're trying to solve
- Your proposed solution
- Any alternatives you've considered

## 🔧 Development Setup

```bash
git clone https://github.com/naeemsabir1/DevHunt.git
cd DevHunt
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your API keys
python app.py
```

## 📝 Code Style

- Use type hints where possible
- Follow existing patterns in the codebase
- Keep scrapers focused and self-contained
- Add docstrings to new modules

## 🔒 Security

- **Never** commit API keys or tokens
- All secrets go in `.env` (which is gitignored)
- If you find a security issue, please report it privately

## 📜 License

By contributing, you agree that your contributions will be licensed under the MIT License.
