from dotenv import load_dotenv
import os
from sqlalchemy import text

load_dotenv()
DATABASE_URL = os.environ.get('DATABASE_URL')

if not DATABASE_URL:
    print('DATABASE_URL not set. Please add it to .env or export it in your shell.')
    print('Example:')
    print('postgresql://postgres:YOUR-PASSWORD@db.lwmsjeyoxjbsiimjdiye.supabase.co:5432/postgres')
    raise SystemExit(1)

from sqlalchemy import create_engine

print('Testing connection to', DATABASE_URL)
engine = create_engine(DATABASE_URL)
try:
    with engine.connect() as conn:
        r = conn.execute(text('SELECT 1'))
        v = r.scalar()
        print('Connection successful, result:', v)
except Exception as e:
    print('Connection failed:', e)
    raise
