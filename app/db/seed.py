"""Reset both databases and load mock data: 10 visits, 3 technicians, 4 waiting customers."""
from .. import config
from . import mongo, postgres

TECHNICIANS = ["Ramesh", "Sanjay", "Imtiaz"]

# (name, appliance, booked slot). Slots 09-11 and 11-13 start full.
BOOKED = [
    ("Asha Patel", "AC", "09-11"),
    ("Ravi Shah", "washing machine", "09-11"),
    ("Meena Joshi", "refrigerator", "09-11"),
    ("Imran Shaikh", "AC", "11-13"),
    ("Kavita Mehta", "geyser", "11-13"),
    ("Suresh Nair", "microwave", "11-13"),
    ("Pooja Trivedi", "AC", "14-16"),
    ("Harish Rao", "washing machine", "14-16"),
    ("Neha Verma", "refrigerator", "16-18"),
    ("Vikram Solanki", "AC", "16-18"),
]
WAITING = [("Anil Kumar", "geyser"), ("Farah Khan", "AC"),
           ("Deepak Chauhan", "microwave"), ("Sneha Iyer", "washing machine")]


def _add_visit(conn, number: int, name: str, appliance: str) -> int:
    customer = conn.execute("INSERT INTO customers (name, phone) VALUES (%s, %s) RETURNING id",
                            (name, f"+91-00000-000{number:02d}")).fetchone()  # fake numbers
    visit = conn.execute("INSERT INTO visits (customer_id, appliance) VALUES (%s, %s) RETURNING id",
                         (customer["id"], appliance)).fetchone()
    return visit["id"]


def reset() -> None:
    postgres.init_schema()
    mongo.clear()
    day = config.visit_date()
    with postgres.connect() as conn:
        for name in TECHNICIANS:
            conn.execute("INSERT INTO technicians (name) VALUES (%s)", (name,))
        taken: dict[str, int] = {}
        for number, (name, appliance, slot) in enumerate(BOOKED, start=1):
            visit_id = _add_visit(conn, number, name, appliance)
            taken[slot] = taken.get(slot, 0) + 1  # nth job in a slot goes to nth technician
            conn.execute("""INSERT INTO bookings (visit_id, technician_id, visit_date, slot, status, reason)
                            VALUES (%s, %s, %s, %s, 'tentative', 'Booked earlier, not yet confirmed')""",
                         (visit_id, taken[slot], day, slot))
        for position, (name, appliance) in enumerate(WAITING, start=1):
            visit_id = _add_visit(conn, len(BOOKED) + position, name, appliance)
            conn.execute("INSERT INTO waiting_list (visit_id, position) VALUES (%s, %s)",
                         (visit_id, position))


if __name__ == "__main__":
    reset()
    print("Mock data loaded.")
