def normalise_phone(phone: str) -> str:
    """Digits with an optional leading +, so the same number written two ways matches.

    A national number (020…) and its international form (+44 20…) still differ: joining
    them needs the country, and a wrong guess would merge two different people.
    """
    digits = "".join(char for char in phone if char.isdigit())
    if phone.strip().startswith("+"):
        return f"+{digits}"
    return f"+{digits[2:]}" if digits.startswith("00") else digits
