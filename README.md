# Book Management System

A web application powered by FastAPI and PostgreSQL to manage a catalog of books and authors.

## Running the Project with Docker Compose

The application is fully containerized. The database and the web server can be started with a single command.

1. Ensure you have Docker and Docker Compose installed.
2. Create a .env file in the root directory of the project with the following configuration:
   POSTGRES_USER=postgres
   POSTGRES_PASSWORD=my_password
   POSTGRES_HOST=localhost
   POSTGRES_PORT=5433
   POSTGRES_DB=book_management
   SECRET_KEY=my_secret_key_should_be_long_and_secure
3. Build and launch the containers:
   docker compose up --build

The web server will be available at: http://localhost:8000
The Swagger UI documentation will be available at: http://localhost:8000/docs

All database migrations are automatically applied on container startup.

## Local Launch (for Development)

1. Set up a virtual environment:
   python -m venv venv
   source venv/bin/activate
2. Install dependencies:
   pip install -r requirements.txt
3. Ensure PostgreSQL is running locally (or in a docker container).
4. Run database migrations:
   alembic upgrade head
5. Start the web server:
   python -m uvicorn app.main:app --reload

## Running Integration Tests

All tests are written with Pytest and verify API endpoints (authentication, input validation, CRUD operations, list filtering, and bulk import/export).

Run tests:
PYTHONPATH=. pytest tests/test_integration.py

## Core Endpoints

* Authentication (JWT):
  - POST /auth/register - Register a user
  - POST /auth/login - Login to receive access and refresh tokens
  - POST /auth/refresh - Refresh access token

* Authors:
  - POST /api/authors - Create an author

* Books:
  - POST /api/books - Create a book
  - GET /api/books - List books (supports filtering by title, author name, genre, and publication year range, pagination limit/offset, and sorting sort_by/sort_order)
  - GET /api/books/{book_id} - Retrieve a book by ID
  - PATCH /api/books/{book_id} - Partially update a book
  - DELETE /api/books/{book_id} - Delete a book

* Bulk Operations:
  - POST /api/books/import - Bulk import books (JSON or CSV files)
  - GET /api/books/export - Export all books (formats: json or csv)

* Health Check:
  - GET /health - Check database connection status
