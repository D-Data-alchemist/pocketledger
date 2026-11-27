from tests.conftest import signup_and_login


def test_signup_returns_user_without_password(client):
    response = client.post(
        "/auth/signup",
        json={"email": "Ada@Example.com", "full_name": "Ada", "password": "s3cure-pass"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "ada@example.com"  # normalised
    assert "password" not in body and "hashed_password" not in body


def test_signup_duplicate_email_is_409(client):
    signup_and_login(client, "ada@example.com")
    response = client.post(
        "/auth/signup",
        json={"email": "ADA@example.com", "full_name": "Ada 2", "password": "s3cure-pass"},
    )
    assert response.status_code == 409


def test_signup_validates_input(client):
    response = client.post(
        "/auth/signup", json={"email": "not-an-email", "full_name": "", "password": "123"}
    )
    assert response.status_code == 422
    assert len(response.json()["detail"]) == 3


def test_login_wrong_password_is_401(client):
    signup_and_login(client, "ada@example.com")
    response = client.post(
        "/auth/login", json={"email": "ada@example.com", "password": "wrong-password"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Incorrect email or password."


def test_login_unknown_email_gives_same_error(client):
    response = client.post(
        "/auth/login", json={"email": "nobody@example.com", "password": "whatever1"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Incorrect email or password."


def test_protected_route_requires_token(client):
    assert client.get("/users/me").status_code == 401
    bad = {"Authorization": "Bearer not-a-real-token"}
    assert client.get("/users/me", headers=bad).status_code == 401


def test_me_returns_current_user(client):
    headers = signup_and_login(client, "ada@example.com")
    response = client.get("/users/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["email"] == "ada@example.com"


def test_signup_creates_empty_ngn_wallet(client):
    headers = signup_and_login(client, "ada@example.com")
    wallet = client.get("/wallets/me", headers=headers).json()
    assert wallet["balance_kobo"] == 0
    assert wallet["currency"] == "NGN"
