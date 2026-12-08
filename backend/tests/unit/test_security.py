from sensorvigil.domain.security import generate_api_key, hash_api_key, verify_api_key


def test_keys_are_unique_and_long() -> None:
    keys = {generate_api_key() for _ in range(100)}
    assert len(keys) == 100
    assert all(len(k) >= 43 for k in keys)  # 32 bytes, url-safe base64


def test_only_the_right_key_verifies() -> None:
    key = generate_api_key()
    stored = hash_api_key(key)
    assert stored != key
    assert verify_api_key(key, stored)
    assert not verify_api_key(key + "x", stored)
