"""Idempotent database seeder for the JABA inventory tracker.

On startup the app calls ``seed_if_empty()``. It creates the three test
accounts (user1, user2, admin) and sample inventory items **only when the
users table is empty**, so restarting the app (or the container) never
duplicates data or overwrites changes made while testing.

It can also be run by hand:

    flask --app run seed
"""

import os

import click
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from .extensions import db
from .models import InventoryItem, User

# Default credentials are documented in README.md. They can be overridden with
# environment variables without touching code.
SEED_USERS = [
    {
        "username": "user1",
        "password_env": "SEED_USER1_PASSWORD",
        "default_password": "Password123!",
        "role": "user",
        "items": [
            ("Dell Latitude Laptop", "Work laptop assigned to user1.", 2),
            ("USB-C Docking Station", "Desk dock for the laptop.", 1),
            ("Wireless Mouse", "Spare peripherals.", 5),
        ],
    },
    {
        "username": "user2",
        "password_env": "SEED_USER2_PASSWORD",
        "default_password": "Password123!",
        "role": "user",
        "items": [
            ("Lab Microscope", "Compound microscope, room 210.", 1),
            ("Safety Goggles", "Box of lab goggles.", 12),
            ("Raspberry Pi 5", "Dev boards for the IoT lab.", 4),
        ],
    },
    {
        "username": "admin",
        "password_env": "SEED_ADMIN_PASSWORD",
        "default_password": "AdminPass123!",
        "role": "admin",
        "items": [
            ("Server Rack Key", "Master key for the server room rack.", 1),
        ],
    },
]


def seed_if_empty() -> bool:
    """Seed users and items when no users exist. Returns True if data was added."""
    user_count = db.session.scalar(select(func.count()).select_from(User))
    if user_count:
        return False

    try:
        for spec in SEED_USERS:
            user = User(username=spec["username"], role=spec["role"])
            user.set_password(os.environ.get(spec["password_env"]) or spec["default_password"])
            db.session.add(user)
            db.session.flush()  # assigns user.id for the items below

            for name, description, quantity in spec["items"]:
                db.session.add(
                    InventoryItem(
                        owner_id=user.id,
                        name=name,
                        description=description,
                        quantity=quantity,
                    )
                )
        db.session.commit()
    except IntegrityError:
        # Another process seeded at the same moment; its data wins.
        db.session.rollback()
        return False

    return True


def register_seed_command(app) -> None:
    @app.cli.command("seed")
    def seed_command():
        """Seed test users and sample items if the database is empty."""
        if seed_if_empty():
            click.echo("Seeded user1, user2, admin and sample inventory items.")
        else:
            click.echo("Database already has users; nothing to seed.")
