# auth/auth_models.py

from pydantic import BaseModel, EmailStr, Field

class RegisterRequest(BaseModel):
    """Ro'yxatdan o'tish uchun so'rov modeli"""
    username: str = Field(..., min_length=3, max_length=50, description="Foydalanuvchi nomi")
    email: EmailStr = Field(..., description="Email manzili")
    password: str = Field(..., min_length=6, max_length=100, description="Parol (kamida 6 ta belgi)")

class LoginRequest(BaseModel):
    """Tizimga kirish uchun so'rov modeli"""
    email: EmailStr = Field(..., description="Email manzili")
    password: str = Field(..., description="Parol")

class SecurityUpdate(BaseModel):
    """Parolni o'zgartirish uchun so'rov modeli"""
    current_password: str = Field(..., description="Joriy parol")
    new_password: str = Field(..., min_length=6, max_length=100, description="Yangi parol")

class UserResponse(BaseModel):
    """Foydalanuvchi ma'lumotlarini qaytarish modeli"""
    username: str
    email: str
    status: str = "active"

class AuthResponse(BaseModel):
    """Autentifikatsiya javob modeli"""
    status: str
    message: str
    token: str | None = None
    user: UserResponse | None = None