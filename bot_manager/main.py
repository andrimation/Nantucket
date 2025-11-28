from fastapi import FastAPI
from pydantic import BaseModel
from manager import start_worker, stop_worker, update_message

app = FastAPI(title="Bot Manager API")

class StartReq(BaseModel):
    username: str

class UpdateReq(BaseModel):
    username: str
    message: str

@app.post("/start_worker")
async def start(req: StartReq):
    start_worker(req.username)
    return {"status": "started"}

@app.post("/stop")
async def stop(req: StartReq):
    stop_worker(req.username)
    return {"status": "stopped"}

@app.post("/update")
async def update(req: UpdateReq):
    update_message(req.username, req.message)
    return {"status": "updated"}
