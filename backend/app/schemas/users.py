from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: str
    email: str
    display_name: str
    role: str


class PreferencesUpdate(BaseModel):
    default_format: str | None = Field(default=None, pattern=r"^(mp4|webm|mkv|mp3|wav|aac|flac)$")
    default_quality: str | None = Field(default=None, pattern=r"^(low|medium|high)$")
