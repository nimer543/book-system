import pytest
import asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.database import Base, engine

@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="module", autouse=True)
async def setup_database(event_loop):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()

@pytest.fixture(scope="module")
async def client(event_loop):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

@pytest.mark.asyncio(loop_scope="module")
async def test_health_check(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}

@pytest.mark.asyncio(loop_scope="module")
async def test_auth_workflow(client):
    response = await client.post("/auth/register", json={
        "username": "user1",
        "email": "user1@example.com",
        "password": "mypassword"
    })
    assert response.status_code == 201
    
    response = await client.post("/auth/register", json={
        "username": "user1",
        "email": "user2@example.com",
        "password": "mypassword"
    })
    assert response.status_code == 400
    
    response = await client.post("/auth/login", data={
        "username": "user1",
        "password": "mypassword"
    })
    assert response.status_code == 200
    tokens = response.json()
    assert "access_token" in tokens
    assert "refresh_token" in tokens
    assert tokens["token_type"] == "bearer"

@pytest.mark.asyncio(loop_scope="module")
async def test_books_workflow(client):
    await client.post("/auth/register", json={
        "username": "user1",
        "email": "user1@example.com",
        "password": "mypassword"
    })
    login_response = await client.post("/auth/login", data={
        "username": "user1",
        "password": "mypassword"
    })
    token = login_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    response = await client.post("/api/authors", json={"name": "George Orwell"}, headers=headers)
    assert response.status_code == 201
    author = response.json()
    author_id = author["id"]

    response = await client.post("/api/books", json={
        "title": "1984",
        "author_id": author_id,
        "genre": "Fiction",
        "publication_year": 1949
    }, headers=headers)
    assert response.status_code == 201
    book = response.json()
    assert book["title"] == "1984"
    book_id = book["id"]

    response = await client.post("/api/books", json={
        "title": "Invalid Year",
        "author_id": author_id,
        "genre": "Fiction",
        "publication_year": 2035
    }, headers=headers)
    assert response.status_code == 422

    response = await client.post("/api/books", json={
        "title": "Invalid Genre",
        "author_id": author_id,
        "genre": "SciFiIncorrect",
        "publication_year": 1950
    }, headers=headers)
    assert response.status_code == 422

    response = await client.get(f"/api/books/{book_id}", headers=headers)
    assert response.status_code == 200
    assert response.json()["title"] == "1984"

    response = await client.patch(f"/api/books/{book_id}", json={
        "title": "Nineteen Eighty-Four"
    }, headers=headers)
    assert response.status_code == 200
    assert response.json()["title"] == "Nineteen Eighty-Four"

    response = await client.get("/api/books", params={"title": "Eighty-Four"}, headers=headers)
    assert response.status_code == 200
    assert len(response.json()) == 1

    response = await client.get("/api/books", params={"author": "Orwell"}, headers=headers)
    assert response.status_code == 200
    assert len(response.json()) == 1

    response = await client.delete(f"/api/books/{book_id}", headers=headers)
    assert response.status_code == 204

    response = await client.get(f"/api/books/{book_id}", headers=headers)
    assert response.status_code == 404

@pytest.mark.asyncio(loop_scope="module")
async def test_import_export_workflow(client):
    import json
    await client.post("/auth/register", json={
        "username": "user1",
        "email": "user1@example.com",
        "password": "mypassword"
    })
    login_response = await client.post("/auth/login", data={
        "username": "user1",
        "password": "mypassword"
    })
    token = login_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    response = await client.post("/api/authors", json={"name": "Aldous Huxley"}, headers=headers)
    author_id = response.json()["id"]

    import_data = [
        {
            "title": "Brave New World",
            "author_id": author_id,
            "genre": "Fantasy",
            "publication_year": 1932
        },
        {
            "title": "Island",
            "author_id": author_id,
            "genre": "Fiction",
            "publication_year": 1962
        }
    ]
    import_bytes = json.dumps(import_data).encode("utf-8")
    
    response = await client.post(
        "/api/books/import",
        files={"file": ("books.json", import_bytes, "application/json")},
        headers=headers
    )
    assert response.status_code == 201
    assert response.json()["imported"] == 2

    response = await client.get("/api/books/export", params={"format": "json"}, headers=headers)
    assert response.status_code == 200
    exported_json = response.json()
    assert len(exported_json) == 2
    assert exported_json[0]["title"] == "Brave New World"

    response = await client.get("/api/books/export", params={"format": "csv"}, headers=headers)
    assert response.status_code == 200
    assert "Brave New World" in response.text
