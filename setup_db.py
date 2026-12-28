"""Create the database with sample data.  Use --reset to delete it and start again."""
import sys
from app import db

db.init(reset="--reset" in sys.argv)
print("Database ready.")
