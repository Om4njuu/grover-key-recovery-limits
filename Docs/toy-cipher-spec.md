# Toy cipher specification

## Purpose

This deliberately small cipher gives the project a fully specified key-recovery task that can be checked classically and implemented as a reversible quantum oracle. It is a teaching example, not a secure cipher.

## Cipher

- Key: 4 bits, denoted `K` (`0x0` through `0xF`).
- Block: 4 bits, for both plaintext `P` and ciphertext `C`.
- Encryption: `E_K(P) = S(P XOR K)`.
- `S` is a 4-bit permutation built from this short reversible gate sequence. Bit 0 is the least significant bit of the 4-bit value:

- Toffoli: `bit2 = bit2 XOR (bit0 AND bit1)`.
- CNOT: `bit1 = bit1 XOR bit0`.
- CNOT: `bit3 = bit3 XOR bit2`.

Each gate is reversible, so their composition is reversible too. The resulting lookup table is:

| Input | S(input) | Input | S(input) |
|---:|---:|---:|---:|
| `0x0` | `0x0` | `0x8` | `0x8` |
| `0x1` | `0x3` | `0x9` | `0xB` |
| `0x2` | `0x2` | `0xA` | `0xA` |
| `0x3` | `0xD` | `0xB` | `0x5` |
| `0x4` | `0xC` | `0xC` | `0x4` |
| `0x5` | `0xF` | `0xD` | `0x7` |
| `0x6` | `0xE` | `0xE` | `0x6` |
| `0x7` | `0x1` | `0xF` | `0x9` |

Hexadecimal values are unsigned 4-bit integers. In the circuit, bit `0` is the least significant bit of that integer.

## Known pair and expected key

Use the plaintext-ciphertext pair:

- `P = 0x6` (`0110`)
- expected `K = 0xB` (`1011`)
- `P XOR K = 0xD`, and `S(0xD) = 0x7`
- therefore `C = E_0xB(0x6) = 0x7` (`0111`)

Because `S` is a permutation, for any fixed `P` and `C` there is exactly one matching key: `K = P XOR S⁻¹(C)`. For this pair, `S⁻¹(0x7) = 0xD`, so the unique key is `0x6 XOR 0xD = 0xB`. The classical exhaustive-search baseline should enumerate all 16 keys and return only `0xB`.

## Oracle behavior

For a key register `K`, the key-checking oracle should apply a phase flip exactly when `E_K(0x6) = 0x7`. Prepare a 4-bit work register as `P XOR K`, apply `S`, compare the result with `C`, phase-mark a match, then reverse the comparison and apply `S⁻¹` to restore the work register. The diffusion step acts on the 4 key qubits.

## Scope note

This cipher intentionally has a tiny key space and a one-step algebraic key recovery. Its short gate-level S-box was chosen so the reversible oracle is less expensive to compile. Grover's algorithm is used here to demonstrate oracle construction, simulation, and resource/noise effects; the experiment does not show a practical cryptographic attack or a speed advantage over classical search at this scale.
