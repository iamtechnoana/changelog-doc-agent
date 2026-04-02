"""Ingest docs into ChromaDB — fetches Mintlify docs and product copy for RAG.

Usage: python scripts/ingest_docs.py
       python scripts/ingest_docs.py --source mintlify
       python scripts/ingest_docs.py --source terminology
       make ingest-docs
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db.database import SessionLocal
from src.db.models import TerminologyRecord
from src.rag.store import DocStore


def ingest_mintlify_docs():
    """Fetch all MDX docs from Mintlify GitHub repo and embed in ChromaDB."""
    from src.integrations.mintlify.client import MintlifyClient

    print("Fetching docs from Mintlify repo...")
    client = MintlifyClient()
    docs = asyncio.get_event_loop().run_until_complete(client.get_all_docs())

    if not docs:
        print("No docs found in Mintlify repo. Is GITHUB_DOCS_REPO configured?")
        return

    print(f"Found {len(docs)} MDX files. Ingesting into ChromaDB...")
    store = DocStore()
    store.ingest_docs_from_repo(docs)
    print(f"Ingested {len(docs)} docs into ChromaDB.")


def ingest_terminology():
    """Load terminology from DB into ChromaDB for RAG retrieval."""
    print("Loading terminology from database...")
    db = SessionLocal()
    try:
        terms = db.query(TerminologyRecord).all()
        if not terms:
            print("No terminology entries. Run `make seed` first.")
            return

        store = DocStore()
        copy_items = [
            {
                "id": f"term_{t.term}",
                "content": f"RetailGrid terminology: '{t.term}' — {t.definition}. {t.usage_context or ''}",
                "source": "terminology_db",
            }
            for t in terms
        ]
        store.ingest_product_copy(copy_items)
        print(f"Ingested {len(terms)} terminology entries into ChromaDB.")
    finally:
        db.close()


def ingest_product_copy():
    """Scrape product copy from retailgrid.io for tone/terminology RAG.

    This fetches visible text from the marketing site to help Claude
    match RetailGrid's tone and terminology even when docs are sparse.
    """
    from src.config import settings

    print(f"Scraping product copy from {settings.retailgrid_app_url}...")

    try:
        from playwright.sync_api import sync_playwright

        pages_to_scrape = [
            {"url": settings.retailgrid_app_url, "id": "app_homepage"},
            {"url": "https://retailgrid.io", "id": "marketing_homepage"},
        ]

        store = DocStore()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            for page_info in pages_to_scrape:
                try:
                    page = browser.new_page()
                    page.goto(page_info["url"], timeout=15000)
                    page.wait_for_load_state("networkidle", timeout=10000)

                    text = page.evaluate("document.body.innerText")
                    page.close()

                    if text and len(text) > 100:
                        store.add_document(
                            doc_id=page_info["id"],
                            content=text[:5000],
                            metadata={"source": "product_copy", "url": page_info["url"]},
                        )
                        print(f"  Ingested {page_info['id']} ({len(text)} chars)")
                    else:
                        print(f"  Skipped {page_info['id']} — insufficient content")

                except Exception as e:
                    print(f"  Failed {page_info['id']}: {e}")

            browser.close()

        print("Product copy ingestion complete.")

    except ImportError:
        print("Playwright not installed. Run: pip install playwright && playwright install chromium")
    except Exception as e:
        print(f"Product copy scraping failed: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest content into ChromaDB for RAG")
    parser.add_argument(
        "--source",
        choices=["mintlify", "terminology", "product-copy", "all"],
        default="all",
        help="What to ingest (default: all)",
    )
    args = parser.parse_args()

    if args.source in ("mintlify", "all"):
        ingest_mintlify_docs()
    if args.source in ("terminology", "all"):
        ingest_terminology()
    if args.source in ("product-copy", "all"):
        ingest_product_copy()

    print("\nDone!")
