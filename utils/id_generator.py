import uuid


def generate_id(prefix: str = "") -> str:
    short_id = uuid.uuid4().hex[:8]
    return f"{prefix}_{short_id}" if prefix else short_id
