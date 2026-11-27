"""Interactively search all keys for the project's 4-bit toy cipher."""

SBOX = (
    0xC, 0x5, 0x6, 0xB,
    0x9, 0x0, 0xA, 0xD,
    0x3, 0xE, 0xF, 0x8,
    0x4, 0x7, 0x1, 0x2,
)

PLAINTEXT = 0x6
CIPHERTEXT = 0x7
EXPECTED_KEY = 0xB


def encrypt(key: int, plaintext: int) -> int:
    """Encrypt one 4-bit block: S(plaintext XOR key)."""
    return SBOX[plaintext ^ key]


def exhaustive_search(plaintext: int, ciphertext: int) -> list[int]:
    """Return every 4-bit key that maps plaintext to ciphertext."""
    return [
        key
        for key in range(16)
        if encrypt(key, plaintext) == ciphertext
    ]


def read_nibble(prompt: str, default: int) -> int:
    """Read one hexadecimal 4-bit value, using default when input is empty."""
    while True:
        raw = input(f"{prompt} [default 0x{default:X}]: ").strip()
        if not raw:
            return default
        try:
            value = int(raw, 16)
        except ValueError:
            print("Please enter one hexadecimal digit from 0 to F (for example, 6).")
            continue
        if 0 <= value <= 0xF:
            return value
        print("That value is outside the 4-bit range 0 to F.")


def main() -> None:
    print("Classical exhaustive search for the 4-bit toy cipher")
    print("Enter a plaintext and its matching ciphertext as hexadecimal values 0-F.")
    print("Press Enter to use the project's example pair: plaintext 0x6, ciphertext 0x7.\n")
    plaintext = read_nibble("Plaintext", PLAINTEXT)
    ciphertext = read_nibble("Ciphertext", CIPHERTEXT)

    matches = exhaustive_search(plaintext, ciphertext)
    print(f"\nPlaintext:  0x{plaintext:X}")
    print(f"Ciphertext: 0x{ciphertext:X}")
    print("Keys tried: 16")
    print("Matching key(s): " + ", ".join(f"0x{key:X}" for key in matches))
    print(f"Found {len(matches)} matching key(s).")
    if plaintext == PLAINTEXT and ciphertext == CIPHERTEXT:
        print(f"For the example pair, the expected key is 0x{EXPECTED_KEY:X}.")


if __name__ == "__main__":
    main()
