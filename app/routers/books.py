from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import joinedload
import csv
import io
import json

from app.database import get_db
from app.models.user import User
from app.models.author import Author
from app.models.book import Book
from app.schemas.book import BookCreate, BookOut, BookUpdate, GenreEnum
from pydantic import BaseModel, Field
from app.routers.dependencies import get_current_user

class AuthorCreate(BaseModel):
    name: str = Field(..., min_length=1)

class AuthorOut(BaseModel):
    id: int
    name: str
    class Config:
        from_attributes = True

router = APIRouter(prefix="/api", tags=["Books & Authors"])


@router.post("/authors", response_model=AuthorOut, status_code=status.HTTP_201_CREATED)
async def create_author(
    author: AuthorCreate, 
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    new_author = Author(name=author.name)
    db.add(new_author)
    await db.commit()
    await db.refresh(new_author)
    return new_author


@router.post("/books", response_model=BookOut, status_code=status.HTTP_201_CREATED)
async def create_book(
    book: BookCreate, 
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user) 
):
    query = select(Author).where(Author.id == book.author_id)
    result = await db.execute(query)
    author_exists = result.scalar_one_or_none()
    
    if not author_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Author with id {book.author_id} not found"
        )

    new_book = Book(
        title=book.title,
        author_id=book.author_id,
        genre=book.genre,
        publication_year=book.publication_year
    )
    
    db.add(new_book)
    await db.commit()
    await db.refresh(new_book)
    return new_book


@router.get("/books", response_model=list[BookOut])
async def list_books(
    title: str | None = Query(None, min_length=1),
    author: str | None = Query(None, min_length=1),
    genre: GenreEnum | None = Query(None),
    year_min: int | None = Query(None, ge=1800),
    year_max: int | None = Query(None, ge=1800),
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    sort_by: str = Query("id", pattern="^(id|title|genre|publication_year)$"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = select(Book).options(joinedload(Book.author))
    
    if title:
        query = query.where(Book.title.ilike(f"%{title}%"))
    if author:
        query = query.join(Book.author).where(Author.name.ilike(f"%{author}%"))
    if genre:
        query = query.where(Book.genre == genre)
    if year_min:
        query = query.where(Book.publication_year >= year_min)
    if year_max:
        query = query.where(Book.publication_year <= year_max)

    field = getattr(Book, sort_by)
    if sort_order == "desc":
        query = query.order_by(field.desc())
    else:
        query = query.order_by(field.asc())

    query = query.limit(limit).offset(offset)
    result = await db.execute(query)
    books = result.scalars().all()
    return books


# Static routes must be declared before dynamic parameterized routes to prevent path conflicts
@router.post("/books/import", status_code=status.HTTP_201_CREATED)
async def import_books(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    content = await file.read()
    books_to_create = []
    
    if file.filename.endswith(".json"):
        try:
            data = json.loads(content.decode("utf-8"))
            if not isinstance(data, list):
                raise ValueError("JSON data must be a list of books")
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid JSON format: {str(e)}"
            )
        
        for idx, item in enumerate(data):
            try:
                validated = BookCreate(**item)
                books_to_create.append(validated)
            except Exception as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Validation error at item {idx}: {str(e)}"
                )

    elif file.filename.endswith(".csv"):
        try:
            stream = io.StringIO(content.decode("utf-8"))
            reader = csv.DictReader(stream)
            for idx, row in enumerate(reader):
                try:
                    if not row.get("title") or not row.get("author_id") or not row.get("genre") or not row.get("publication_year"):
                        raise ValueError("Missing required fields: title, author_id, genre, publication_year")
                    
                    validated = BookCreate(
                        title=row["title"],
                        author_id=int(row["author_id"]),
                        genre=row["genre"],
                        publication_year=int(row["publication_year"])
                    )
                    books_to_create.append(validated)
                except Exception as e:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Validation error at row {idx + 1}: {str(e)}"
                    )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid CSV format: {str(e)}"
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Please upload a JSON or CSV file."
        )

    if not books_to_create:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No books found in the file"
        )

    # Verify that all referenced author IDs exist in the database
    author_ids = {b.author_id for b in books_to_create}
    author_query = select(Author.id).where(Author.id.in_(author_ids))
    author_result = await db.execute(author_query)
    existing_author_ids = set(author_result.scalars().all())
    
    missing_ids = author_ids - existing_author_ids
    if missing_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Authors with ids {list(missing_ids)} do not exist"
        )

    new_books = [
        Book(
            title=b.title,
            author_id=b.author_id,
            genre=b.genre,
            publication_year=b.publication_year
        ) for b in books_to_create
    ]
    db.add_all(new_books)
    try:
        await db.commit()
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error during import: {str(e)}"
        )
        
    return {"status": "success", "imported": len(new_books)}


@router.get("/books/export")
async def export_books(
    format: str = Query("json", pattern="^(json|csv)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = select(Book)
    result = await db.execute(query)
    books = result.scalars().all()
    
    if format == "json":
        data = [
            {
                "id": b.id,
                "title": b.title,
                "author_id": b.author_id,
                "genre": b.genre,
                "publication_year": b.publication_year
            } for b in books
        ]
        content = json.dumps(data, indent=2)
        return StreamingResponse(
            io.BytesIO(content.encode("utf-8")),
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=books.json"}
        )
        
    elif format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["id", "title", "author_id", "genre", "publication_year"])
        for b in books:
            writer.writerow([b.id, b.title, b.author_id, b.genre, b.publication_year])
            
        content = output.getvalue()
        return StreamingResponse(
            io.BytesIO(content.encode("utf-8")),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=books.csv"}
        )
@router.get("/books/{book_id}", response_model=BookOut)
async def get_book(
    book_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = select(Book).where(Book.id == book_id)
    result = await db.execute(query)
    book = result.scalar_one_or_none()
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with id {book_id} not found"
        )
    return book


@router.patch("/books/{book_id}", response_model=BookOut)
async def update_book(
    book_id: int,
    book_data: BookUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = select(Book).where(Book.id == book_id)
    result = await db.execute(query)
    book = result.scalar_one_or_none()
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with id {book_id} not found"
        )

    update_dict = book_data.model_dump(exclude_unset=True)
    if "author_id" in update_dict and update_dict["author_id"] is not None:
        author_query = select(Author).where(Author.id == update_dict["author_id"])
        author_result = await db.execute(author_query)
        if not author_result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Author with id {update_dict['author_id']} not found"
            )

    for key, value in update_dict.items():
        setattr(book, key, value)

    await db.commit()
    await db.refresh(book)
    return book


@router.delete("/books/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_book(
    book_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = select(Book).where(Book.id == book_id)
    result = await db.execute(query)
    book = result.scalar_one_or_none()
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with id {book_id} not found"
        )
    await db.delete(book)
    await db.commit()
    return None


