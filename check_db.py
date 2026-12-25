
import sqlite3

conn = sqlite3.connect("data/auth.db")
cursor = conn.cursor()

# Check users table structure
cursor.execute("PRAGMA table_info(users)")
columns = cursor.fetchall()

print("Users table columns:")
for column in columns:
    print(column[1])

# Count registered users
cursor.execute("SELECT COUNT(*) FROM users")
print("\nTotal registered users:", cursor.fetchone()[0])

conn.close()
