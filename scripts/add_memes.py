#!/usr/bin/env python3
"""
Add meme records to the app database from existing image URLs (e.g. Supabase public/signed URLs).

Usage:
  python scripts/add_memes.py <url1> [<url2> ...]

Example:
  python scripts/add_memes.py https://your-supabase-url/storage/v1/object/public/memes/img1.jpg https://...
"""
import sys
from database import SessionLocal
from models import Meme


def main(urls):
    if not urls:
        print("Provide at least one image URL as an argument")
        return

    db = SessionLocal()
    try:
        created = []
        for url in urls:
            m = Meme(title="", image_url=url, category=None)
            db.add(m)
            created.append(url)
        db.commit()
        print(f"Added {len(created)} memes to the database")
        for u in created:
            print(" -", u)
    except Exception as e:
        db.rollback()
        print("Error adding memes:", e)
    finally:
        db.close()


if __name__ == "__main__":
    main(sys.argv[1:])
