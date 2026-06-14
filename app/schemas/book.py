from pydantic import BaseModel, Field, field_validator
from enum import Enum
from datetime import datetime

class GenreEnum(str, Enum):
    FICTION = "Fiction"                
    NON_FICTION = "Non-Fiction"         
    FANTASY = "Fantasy"                 
    SCI_FI = "Science Fiction"          
    MYSTERY = "Mystery"                 
    THRILLER = "Thriller"               
    ROMANCE = "Romance"                 
    BIOGRAPHY = "Biography"

class BookCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    author_id: int
    genre: GenreEnum
    publication_year: int = Field(..., ge=1800)

    @field_validator('publication_year')
    def check_current_year(cls, v):
        current_year = datetime.now().year
        if v > current_year:
            raise ValueError(f"The year of publication cannot be later than the current one ({current_year})")
        return v


class BookOut(BaseModel):
    id: int
    title: str
    author_id: int
    genre: GenreEnum
    publication_year: int
    class Config:
        from_attributes = True


class BookUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=255)
    author_id: int | None = None
    genre: GenreEnum | None = None
    publication_year: int | None = Field(None, ge=1800)

    @field_validator('publication_year')
    def check_current_year(cls, v):
        if v is None:
            return v
        current_year = datetime.now().year
        if v > current_year:
            raise ValueError(f"The year of publication cannot be later than the current one ({current_year})")
        return v