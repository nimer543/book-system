from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from fastapi.security import OAuth2PasswordRequestForm
from app.schemas.user import UserCreate, UserOut
from app.database import get_db
from app.services.auth import get_password_hash
from app.models.user import User
from app.schemas.user import Token
from sqlalchemy import select
from app.services.auth import verify_password, create_token
from datetime import timezone, timedelta
from app.config import settings 
import jwt



router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(user_data: UserCreate, db: AsyncSession = Depends(get_db)):
    hashed_password = await run_in_threadpool(get_password_hash, user_data.password)
    
    new_user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=hashed_password
    )

    db.add(new_user)

    try:
        await db.commit()
        await db.refresh(new_user)
        return new_user
    
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this username or email already exist"
        )



@router.post("/login", response_model=Token)
async def login_user(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    
    
    query = select(User).where(User.username == form_data.username)
    result = await db.execute(query)
    user = result.scalar_one_or_none()
    
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorect data",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
    is_password_correct = await run_in_threadpool(verify_password, form_data.password, user.hashed_password)
    
    if not is_password_correct:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorect data",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_token(data={"sub": str(user.id)}, expires_delta=access_delta)

    refresh_delta = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    refresh_token = create_token(data={"sub": str(user.id), "type": "refresh"}, expires_delta=refresh_delta)

    return {
        "access_token": access_token, 
        "refresh_token": refresh_token, 
        "token_type": "bearer"
    }


@router.post("/refresh", response_model=Token)
async def refresh_access_token(refresh_token: str):
    try:
        
        payload = jwt.decode(refresh_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: str = payload.get("sub")
        token_type: str = payload.get("type")
        
        
        if user_id is None or token_type != "refresh":
            raise HTTPException(status_code=401, detail="Incorect token")
            
        
        access_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        new_access_token = create_token(data={"sub": user_id}, expires_delta=access_delta)
        
       
        refresh_delta = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        new_refresh_token = create_token(data={"sub": user_id, "type": "refresh"}, expires_delta=refresh_delta)
        
        return {
            "access_token": new_access_token, 
            "refresh_token": new_refresh_token, 
            "token_type": "bearer"
        }
        
    except jwt.ExpiredSignatureError:
        
        raise HTTPException(status_code=401, detail="Please login again")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")