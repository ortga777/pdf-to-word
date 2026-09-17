import os

os.environ.setdefault("PLATFORM_DB_PATH", "/tmp/pdf-to-word-test.sqlite3")

from app.platform import authenticate, create_api_key, create_session, create_user, get_user_from_session, init_platform_db


def test_platform_account_session_and_api_key():
    init_platform_db()
    email = "test-v24@example.invalid"
    try:
        user_id, _ = create_user(email, "strong-password-123")
    except ValueError:
        user = authenticate(email, "strong-password-123")
        assert user is not None
        user_id = user["id"]
    assert authenticate(email, "wrong-password") is None
    token = create_session(user_id)
    user = get_user_from_session(token)
    assert user and user["id"] == user_id
    key_id, raw = create_api_key(user_id, "test")
    assert key_id > 0 and raw.startswith("ptw_")
