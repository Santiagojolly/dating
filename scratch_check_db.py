import sqlite3

conn = sqlite3.connect("users.db")
cursor = conn.cursor()
try:
    cursor.execute("SELECT id, username, email, gender, interested_in FROM users")
    rows = cursor.fetchall()
    print("Users in DB:")
    for row in rows:
        print(row)
except Exception as e:
    print("Error:", e)
finally:
    conn.close()
