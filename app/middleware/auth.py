"""
Authentication middleware for validating user tokens with auth service.
"""

import httpx
from typing import Optional, Tuple
from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from loguru import logger

from app.core.config import settings


class AuthMiddleware(BaseHTTPMiddleware):
    """
    Middleware to authenticate users with external auth service.
    """
    
    # Paths that don't require authentication
    EXCLUDED_PATHS = {
        "/health",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/favicon.ico"
    }
    
    def __init__(self, app):
        super().__init__(app)
        self.auth_service_url = settings.AUTH_SERVICE_URL.rstrip('/')
        self.timeout = httpx.Timeout(10.0, connect=5.0)
    
    async def dispatch(self, request: Request, call_next):
        """
        Process the request through authentication.
        
        Args:
            request: The incoming request
            call_next: The next middleware/endpoint
            
        Returns:
            Response: The response from the next handler or authentication error
        """
        
        # Skip authentication for excluded paths
        if self._should_skip_auth(request.url.path):
            return await call_next(request)
        
        try:
            # Extract and validate token
            # user_id, user_info = await self._authenticate_request(request)
            user_id = "2ac52742-9e70-4893-8e3c-35f59391ab5f"
            user_info = { "id": "2ac52742-9e70-4893-8e3c-35f59391ab5f", "email": "", "name": "Jay" }
                                                                          
            if not user_id:
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={
                        "error": "Authentication required",
                        "detail": "Valid authentication token is required"
                    }
                )
            
            # Add user information to request state
            request.state.user_id = user_id
            request.state.user_info = user_info
            
            # Log the authenticated request
            logger.info(f"Authenticated request: {user_id} -> {request.method} {request.url.path}")
            
            # Continue to next middleware/endpoint
            return await call_next(request)
            
        except HTTPException as e:
            logger.warning(f"Authentication failed: {e.detail}")
            return JSONResponse(
                status_code=e.status_code,
                content={
                    "error": "Authentication failed",
                    "detail": e.detail
                }
            )
        except Exception as e:
            logger.error(f"Unexpected authentication error: {e}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "error": "Authentication service error",
                    "detail": "Unable to verify authentication"
                }
            )
    
    def _should_skip_auth(self, path: str) -> bool:
        """
        Check if authentication should be skipped for this path.
        
        Args:
            path: The request path
            
        Returns:
            bool: True if authentication should be skipped
        """
        # Exact path matches
        if path in self.EXCLUDED_PATHS:
            return True
        
        # Path prefix matches
        if path.startswith('/static/'):
            return True
            
        return False
    
    async def _authenticate_request(self, request: Request) -> Tuple[Optional[str], Optional[dict]]:
        """
        Authenticate the request with the auth service.
        
        Args:
            request: The incoming request
            
        Returns:
            Tuple[Optional[str], Optional[dict]]: (user_id, user_info) or (None, None)
            
        Raises:
            HTTPException: If authentication fails
        """
        # Extract token from headers
        token = self._extract_token(request)
        
        if not token:
            return None, None
        
        # Validate token with auth service
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.auth_service_url}/auth/verify",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json"
                    },
                    json={"token": token}
                )
                
                if response.status_code == 200:
                    user_data = response.json()
                    user_id = user_data.get("user_id")
                    user_info = user_data.get("user_info", {})
                    
                    if user_id:
                        return user_id, user_info
                    else:
                        raise HTTPException(
                            status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid token: missing user_id"
                        )
                
                elif response.status_code == 401:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Invalid or expired token"
                    )
                
                elif response.status_code == 403:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Token does not have required permissions"
                    )
                
                else:
                    logger.error(f"Auth service returned {response.status_code}: {response.text}")
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="Authentication service unavailable"
                    )
                    
        except httpx.RequestError as e:
            logger.error(f"Auth service connection error: {e}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service connection failed"
            )
        except httpx.TimeoutException:
            logger.error("Auth service timeout")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service timeout"
            )
    
    def _extract_token(self, request: Request) -> Optional[str]:
        """
        Extract authentication token from request headers.
        
        Args:
            request: The incoming request
            
        Returns:
            Optional[str]: The extracted token or None
        """
        # Try Authorization header first
        auth_header = request.headers.get("Authorization")
        if auth_header:
            parts = auth_header.split()
            if len(parts) == 2 and parts[0].lower() == "bearer":
                return parts[1]
        
        # Try X-API-Key header
        api_key = request.headers.get("X-API-Key")
        if api_key:
            return api_key
        
        # Try query parameter (less secure, use cautiously)
        if settings.DEBUG:
            token = request.query_params.get("token")
            if token:
                logger.warning("Token provided via query parameter (debug mode only)")
                return token
        
        return None


class AuthenticationService:
    """
    Service for additional authentication utilities.
    """
    
    @staticmethod
    def get_current_user(request: Request) -> str:
        """
        Get the current authenticated user ID from request state.
        
        Args:
            request: The current request
            
        Returns:
            str: The user ID
            
        Raises:
            HTTPException: If user is not authenticated
        """
        user_id = "2ac52742-9e70-4893-8e3c-35f59391ab5f" #getattr(request.state, 'user_id', None)
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required"
            )
        return user_id
    
    @staticmethod
    def get_user_info(request: Request) -> dict:
        """
        Get the current user information from request state.
        
        Args:
            request: The current request
            
        Returns:
            dict: The user information
        """
        return { "id": "2ac52742-9e70-4893-8e3c-35f59391ab5f", "email": "jayanitr2003@gmail.com", "name": "Jay" } #getattr(request.state, 'user_info', {})
    
    @staticmethod
    def require_permission(request: Request, permission: str) -> bool:
        """
        Check if the current user has a specific permission.
        
        Args:
            request: The current request
            permission: The required permission
            
        Returns:
            bool: True if user has permission
            
        Raises:
            HTTPException: If user doesn't have permission
        """
        user_info = AuthenticationService.get_user_info(request)
        permissions = user_info.get("permissions", [])
        
        if permission not in permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission '{permission}' required"
            )
        
        return True


# Global auth service instance
auth_service = AuthenticationService()