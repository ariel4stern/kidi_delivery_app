from ec_dal_counting_table import create_counting_table,refresh_output_counting_table
from ec_router_counting_table import counting_router
from fastapi import FastAPI
app = FastAPI()

create_counting_table()
app.include_router(counting_router)
