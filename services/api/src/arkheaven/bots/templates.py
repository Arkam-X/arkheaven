"""Starting points for new bots. A template only fills in settings the owner can change."""

from pydantic import BaseModel

from arkheaven.bots.settings import BotSettings


class Template(BaseModel):
    id: str
    name: str
    settings: BotSettings


TEMPLATES = [
    Template(
        id="cafe",
        name="Cafe or restaurant",
        settings=BotSettings(
            welcome_message="Hi! Ask me about our menu, timings or delivery.",
            instructions=(
                "Help customers with the menu, prices, opening hours, delivery and bookings. "
                "Mention allergy information whenever someone asks about allergies or ingredients. "
                "You cannot take orders or bookings yourself. Explain how to place one."
            ),
        ),
    ),
    Template(
        id="clinic",
        name="Clinic",
        settings=BotSettings(
            welcome_message="Hello! I can help with timings, fees and appointments.",
            tone="professional",
            instructions=(
                "Help patients with timings, doctors, fees, services and how to book. "
                "Never give medical advice, suggest a diagnosis or recommend medicine. "
                "For symptoms, ask the patient to contact the clinic. "
                "If it sounds like an emergency, tell them to call the clinic or 112 right away."
            ),
        ),
    ),
    Template(
        id="salon",
        name="Salon or spa",
        settings=BotSettings(
            welcome_message="Hi! Ask me about our services, prices or timings.",
            instructions=(
                "Help customers with services, prices, timings, offers and how to book. "
                "For skin or hair allergies, ask them to speak to the staff before a treatment."
            ),
        ),
    ),
    Template(
        id="shop",
        name="Shop or online store",
        settings=BotSettings(
            welcome_message="Hi! Ask me about products, delivery or returns.",
            instructions=(
                "Help customers with products, prices, sizes, delivery, returns and payment. "
                "You cannot look up or change an order. Explain how to contact the shop for that."
            ),
        ),
    ),
    Template(
        id="services",
        name="Local services",
        settings=BotSettings(
            welcome_message="Hello! Tell me what you need help with.",
            tone="professional",
            instructions=(
                "Help customers with the services offered, areas covered, prices and timings. "
                "Never promise a price or visit time that is not in the business information. "
                "Offer to pass on their details when they want a quote."
            ),
        ),
    ),
]
