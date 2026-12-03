from fastapi import HTTPException, Header
from dotenv import load_dotenv
import os

load_dotenv()


def verify_access_token(token: str = Header()):
    if token != os.getenv("ACCESS_TOKEN"):
        raise HTTPException(status_code=401,detail="Unauthorized")



    
        