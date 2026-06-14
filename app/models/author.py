from sqlalchemy import Column, Integer, String, Float, ForeignKey
from app.database import Base
from sqlalchemy.orm import relationship

class Author(Base):
    __tablename__ = "authors"
    id = Column(Integer,primary_key=True,index=True)
    name = Column(String, nullable=False)
    books = relationship("Book", back_populates="author", cascade="all, delete-orphan")