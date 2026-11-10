from incident_platform.security import hash_password, verify_password


def test_password_hashes_use_unique_salts_and_reject_invalid_credentials():
    first = hash_password('A good demo password!')
    second = hash_password('A good demo password!')
    assert first != second
    assert verify_password('A good demo password!', first)
    assert not verify_password('wrong password', first)
    assert not verify_password('password', 'broken hash')
