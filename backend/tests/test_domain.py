import pytest

from app.domain.validation import is_valid_flag_key


@pytest.mark.parametrize("key", ["new-checkout", "abc", "a1-b2", "a" * 64])
def test_valid_flag_keys(key: str) -> None:
    assert is_valid_flag_key(key)


@pytest.mark.parametrize(
    "key", ["ab", "a" * 65, "New-Checkout", "-abc", "abc-", "a--b", "a_b", "a b", ""]
)
def test_invalid_flag_keys(key: str) -> None:
    assert not is_valid_flag_key(key)
