import asyncio

from .engine import create_db_and_tables

if __name__ == "__main__":
    asyncio.run(create_db_and_tables())
