import random
import string


def generate_short_code(length: int = 6) -> str:
    """Generate kode acak untuk short link (huruf besar/kecil + angka)."""
    characters = string.ascii_letters + string.digits
    return "".join(random.choices(characters, k=length))
