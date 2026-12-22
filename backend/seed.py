from datetime import datetime, timedelta

from .domain import Lead, CallInput, record
from .storage import Store

NAMES = """Aarav Kale|Meera Shetty|Ishaan Rao|Tara Menon|Kabir Saini|Riya Patil|Devika Das|Manav Joshi
Naina Ghosh|Arjun Pillai|Kavya Reddy|Nikhil Shah|Ananya Desai|Rohan Bhat|Neha Jain|Aditya Roy
Simran Gill|Vihaan Malik|Aditi Nair|Varun Saha|Pooja Mishra|Raghav Iyer|Sneha Bansal|Farhan Khan
Priya Kulkarni|Sahil Verma|Zoya Ali|Vivek Kumar|Diya Kapoor|Raj Mehta|Anjali Gupta|Kunal Sen""".replace("\n", "|").split("|")
SOURCES = ["Retail partner", "Kirana store", "Website enquiry", "Referral", "Distributor"]
TYPES = ["Personal", "Business", "Two-wheeler", "Education"]


def seed(store: Store, now: datetime):
    existing = {lead.id for lead in store.leads()}
    for i, name in enumerate(NAMES):
        key = f"L{i+1:03}"
        if key in existing:
            continue
        created = now - timedelta(days=i+5)
        lead = Lead(id=key, name=name, masked_phone=f"+91 XXXXX XX{100+i}",
                    loan_amount_inr=50000 + (i * 7 % 15) * 10000, loan_type=TYPES[i % 4],
                    source=SOURCES[i % 5], status="new", interest_level="unknown",
                    created_at=created, updated_at=created)
        scenario = i % 11
        entry = None
        if scenario != 7:
            due = None
            outcome = "answered"
            notes = "Discussed repayment terms."
            if scenario < 4:
                due = now + timedelta(hours=(-2, 0, 2, 24)[scenario])
                outcome, notes = "callback", "Requested a callback."
            elif scenario == 8:
                outcome, notes = "no_answer", "No response."
            elif scenario == 9:
                outcome, notes = "not_interested", "Declined the offer."
            elif scenario == 10:
                notes = "Requested no more calls."
            data = CallInput(id="seed", expected_version=0, outcome=outcome,
                             rough_notes=notes, follow_up_at=due, opted_out=scenario == 10,
                             interest_level={3: "high", 4: "high", 5: "medium"}.get(scenario, "low"))
            entry = record(lead, data, now - timedelta(hours=26+i))
            lead = entry.lead.model_copy(update={"version": 0})
            entry = entry.model_copy(update={"lead": lead, "request": None})
        store.write(key, 0, lead.model_dump_json(), entry)
