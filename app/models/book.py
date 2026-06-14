from sqlalchemy import Column, Integer, String, Float, ForeignKey
from app.database import Base
from sqlalchemy.orm import relationship


class Book(Base):
     __tablename__ = "books"
     id = Column(Integer,primary_key=True, index=True)
     title = Column(String,index=True,nullable=False)
     author_id = Column(Integer, ForeignKey("authors.id"),nullable=False)
     genre = Column(String, nullable=False, index=True)
     publication_year = Column(Integer, nullable=False)
     author = relationship("Author", back_populates="books")