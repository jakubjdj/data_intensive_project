import os

COUNTRIES = {"FI": "Finland", "SE": "Sweden", "DE": "Germany"}
ROLES = ("Employee", "Local IT", "Global IT", "Administrator")
STATUSES = ("Open", "In Progress", "Resolved", "Closed")
CATEGORIES = ("Hardware", "Software", "Network", "Access", "Email", "Other")
PRIORITIES = ("Low", "Normal", "High", "Critical")


def database_url(country):
    if country not in (*COUNTRIES, "GLOBAL"):
        raise ValueError("Unknown database")
    port = {"FI": 5433, "SE": 5434, "DE": 5435, "GLOBAL": 5436}[country]
    return os.getenv(f"DATABASE_URL_{country}",
                     f"postgresql://incident:prototype@127.0.0.1:{port}/incidents")
