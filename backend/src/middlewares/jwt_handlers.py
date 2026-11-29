import jwt
from jwt import ExpiredSignatureError, InvalidTokenError
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials 
from fastapi import Depends, HTTPException
from ..core.config import settings
from typing import Annotated
from ..services.user import UserService
from ..core.dependencies import get_user_service

security_scheme = HTTPBearer(auto_error=False)

async def get_current_user(credentials: Annotated[HTTPAuthorizationCredentials , Depends(security_scheme)], service: UserService = Depends(get_user_service)):
    if credentials is None:
        return None
    
    try:
        token = credentials.credentials
        payload = jwt.decode(token, settings.jwt.secret, algorithms=settings.jwt.algorithm)
        return await service.get_by_id(payload.get("id"))
    except ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Expired token")
    except InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")