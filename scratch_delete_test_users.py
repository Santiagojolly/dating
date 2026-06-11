import sqlite3

conn = sqlite3.connect("users.db")
cursor = conn.cursor()
try:
    # Get user IDs of test users to delete their reactions too
    cursor.execute("SELECT id FROM users WHERE username IN ('alice', 'bob', 'charlie')")
    user_ids = [row[0] for row in cursor.fetchall()]
    
    if user_ids:
        placeholders = ",".join("?" for _ in user_ids)
        # Delete reactions
        cursor.execute(f"DELETE FROM reactions WHERE user_id IN ({placeholders})", user_ids)
        # Delete matches
        cursor.execute(f"DELETE FROM matches WHERE user1_id IN ({placeholders}) OR user2_id IN ({placeholders})", user_ids + user_ids)
        # Delete messages
        cursor.execute(f"DELETE FROM messages WHERE sender_id IN ({placeholders})", user_ids)
        # Delete users
        cursor.execute(f"DELETE FROM users WHERE id IN ({placeholders})", user_ids)
        
    conn.commit()
    print("Deleted test users and their reactions/matches/messages.")
except Exception as e:
    print("Error:", e)
finally:
    conn.close()
