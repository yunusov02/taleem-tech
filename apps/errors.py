from fastapi import HTTPException, status


class CentreAccessDenied(HTTPException):
    def __init__(
        self,
        status_code=status.HTTP_403_FORBIDDEN, 
        detail = "You are not allowed to access this Centre", 
    ):
        
        super().__init__(status_code, detail)




class ResourceNotFound(HTTPException):
    def __init__(self, resource: str = "Resource"):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{resource} not found."
        )


