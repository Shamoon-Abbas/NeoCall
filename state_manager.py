import re

def extract_entities(user_text, state):
    match = re.search(r"(\d+)", user_text)
    if match:
        state["call_volume"] = int(match.group(1))

    unit_match = re.search(r"(per\s+(day|week|month))", user_text.lower())
    if unit_match:
        state["frequency"] = unit_match.group(0)

    return state
