from fastapi import FastAPI, Request,HTTPException, Header,Depends
from pydantic import BaseModel
from manager import BotsManager
import asyncio
from models import TaskPayload,TaskList,StartBotReq,UpdateReq,TaskResponseLight,UserIdRequest
from price_listener import PriceSubscriber
from price_listener_15m import Candle15mSubscriber
import os

print("NANTUCKET_LOG: >>> LOADED bot_manager/main.py")

app = FastAPI(title="Bot Manager API")
manager = BotsManager()   # ✔️ tworzymy managera globalnie (tylko raz!)
price_listener_task: asyncio.Task | None = None
kline_15m_listener_task: asyncio.Task | None = None
INTERNAL_KEY = os.getenv("INTERNAL_KEY")

# INTERNAL_KEY check function
def verify_internal_call(x_internal_key: str = Header(None)):
    if x_internal_key != INTERNAL_KEY:
        raise HTTPException(status_code=403, detail="Forbidden")

# Eventy --------------------------

@app.on_event("startup")
async def startup_event():
    global price_listener_task
    global kline_15m_listener_task

    print("NANTUCKET_LOG: Bot Manager starting up...")
    sub = PriceSubscriber(manager)
    sub15m = Candle15mSubscriber(manager)
    price_listener_task = asyncio.create_task(sub.run())
    kline_15m_listener_task = asyncio.create_task(sub15m.run())
    print("NANTUCKET_LOG: Prices subscription")
    asyncio.create_task(manager.create_and_fill_BTCUSDC_queue())
    asyncio.create_task(start_all_workers_async())
    print("NANTUCKET_LOG: Start all workers")
    # można też uruchamiać background task:
    # asyncio.create_task(redis_listener())
    manager.start_event_loop()

async def start_all_workers_async():
    # w asynchronicznych używamy tylko asyncio.sleep ! nigdy time.sleep !
    await asyncio.sleep(3)

    print("NANTUCKET_LOG: Loading active users for bots...")
    await manager.start_workers_for_all_active_users()

# ENDPOINTY -----------------------
# To poniżej możliwe dopiero po podaniu przez usera kluczy API !!
@app.post("/start_worker_for_user")
async def start_worker(req: StartBotReq,_=Depends(verify_internal_call)):
    manager.start_worker_for_user(req)
    return {"status": "started"}

@app.post("/stop_worker/{user_id}")
async def stop_worker(user_id: int,_=Depends(verify_internal_call)):
    manager.stop_worker(user_id)
    return {"status": "stopped"}

@app.post("/delete_worker")
async def delete_worker(req: UserIdRequest,_=Depends(verify_internal_call)):
    manager.stop_worker(req.user_id)
    return {"status": "deleted"}

@app.get("/get_user_bot_status/{user_id}")
async def get_user_bot_status(user_id: int,_=Depends(verify_internal_call)):
    status = manager.get_worker_status(user_id)
    return status

###### Binance ######
@app.post("/check_if_pair_valid")
async def check_if_pair_valid(req: Request,_=Depends(verify_internal_call)):
    data = await req.json()
    pair = data.get("pair","").upper().strip()
    return {"pair_valid":pair in manager.global_symbol_cache.keys()}

###### Tasks #######
@app.post("/create_tasks")
async def create_tasks(payload: TaskList,_=Depends(verify_internal_call)):
    await manager.create_tasks(payload)
    return {"status": "ok", "count": len(payload.tasks)}

@app.post("/create_remove_and_update_tasks")
async def create_remove_and_update_tasks(request: Request,_=Depends(verify_internal_call)):
    try:
        data = await request.json()
        tasksToRemove = {}
        tasksToExecute = {}

        task_remove_ids = data.get("remove", [])
        for item in task_remove_ids:
            owner_id = int(item.get("owner_id"))
            task_id = int(item.get("task_id"))
            if owner_id is None or task_id is None:
                continue
            tasksToRemove.setdefault(owner_id,[]).append(task_id)

        task_execute_ids = data.get("execute", [])
        for item in task_execute_ids:
            owner_id = int(item.get("owner_id"))
            task_id = int(item.get("task_id"))
            if owner_id is None or task_id is None:
                continue
            tasksToExecute.setdefault(owner_id, []).append(task_id)

        tasks_to_create = data.get("create", [])
        tasks_to_create_payloads = [TaskPayload.parse_obj(d) for d in tasks_to_create]
        await manager.create_tasks(tasks_to_create_payloads)

        tasks_updates = data.get("update", [])
        tasks_updates_payloads = [TaskPayload.parse_obj(d) for d in tasks_updates]

        if tasksToRemove:
            await manager.remove_tasks_from_bots(tasksToRemove)

        if tasks_updates:
            await manager.update_tasks_in_bots(tasks_updates_payloads)

        if tasksToExecute:
            await manager.execute_tasks_in_bots(tasksToExecute)

    except Exception as e:
        print("NANTUCKET_LOG: remove_and_update_tasks ",e)

@app.get("/get_ui_tasks_info/{user_id}", response_model=list[TaskResponseLight])
async def get_ui_tasks_info(user_id: int,_=Depends(verify_internal_call)):
    worker = manager.workers.get(user_id)
    if not worker:
        return []

    # print("NANTUCKET_LOG: worker in get_ui",worker)
    # for task in worker.tasks:
    #     print(task,task.id)

    try:
        return worker.tasks

    except Exception as e:
        print("NANTUCKET_LOG: get_ui_tasks_info error:", e)
        return []
