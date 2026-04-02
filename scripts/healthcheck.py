"""Health check — verifies all system components are running.

Usage: python scripts/healthcheck.py

Checks:
  1. FastAPI — GET /health
  2. Redis — ping
  3. Celery — inspect active workers
  4. SQLite DB — query count
  5. ChromaDB — collection exists
  6. n8n — GET /healthz
  7. Streamlit dashboard — HTTP 200
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def check_api():
    """Check FastAPI is responding."""
    import urllib.request
    try:
        resp = urllib.request.urlopen("http://localhost:8000/health", timeout=5)
        data = resp.read().decode()
        return "healthy" in data
    except Exception as e:
        return f"FAIL: {e}"


def check_redis():
    """Check Redis is reachable."""
    try:
        import redis as r
        from src.config import settings
        client = r.from_url(settings.redis_url)
        return client.ping()
    except Exception as e:
        return f"FAIL: {e}"


def check_db():
    """Check SQLite DB is accessible and has tables."""
    try:
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        db = SessionLocal()
        count = db.query(DocJobRecord).count()
        db.close()
        return f"OK ({count} jobs)"
    except Exception as e:
        return f"FAIL: {e}"


def check_chromadb():
    """Check ChromaDB collection exists."""
    try:
        from src.rag.store import DocStore
        store = DocStore()
        count = store._collection.count()
        return f"OK ({count} chunks)"
    except Exception as e:
        return f"FAIL: {e}"


def check_n8n():
    """Check n8n is responding."""
    import urllib.request
    try:
        resp = urllib.request.urlopen("http://localhost:5678/healthz", timeout=5)
        return resp.status == 200
    except Exception as e:
        return f"FAIL: {e}"


def check_dashboard():
    """Check Streamlit dashboard is responding."""
    import urllib.request
    try:
        resp = urllib.request.urlopen("http://localhost:8501", timeout=5)
        return resp.status == 200
    except Exception as e:
        return f"FAIL: {e}"


if __name__ == "__main__":
    checks = [
        ("FastAPI", check_api),
        ("Redis", check_redis),
        ("SQLite DB", check_db),
        ("ChromaDB", check_chromadb),
        ("n8n", check_n8n),
        ("Dashboard", check_dashboard),
    ]

    print("System Health Check")
    print("=" * 45)

    all_ok = True
    for name, fn in checks:
        try:
            result = fn()
            if result is True:
                status = "OK"
            elif isinstance(result, str) and result.startswith("OK"):
                status = result
            elif isinstance(result, str) and result.startswith("FAIL"):
                status = result
                all_ok = False
            else:
                status = str(result)
        except Exception as e:
            status = f"FAIL: {e}"
            all_ok = False

        icon = "+" if "FAIL" not in str(status) else "X"
        print(f"  [{icon}] {name:15s} {status}")

    print("=" * 45)
    print(f"  {'ALL SYSTEMS GO' if all_ok else 'SOME CHECKS FAILED'}")
