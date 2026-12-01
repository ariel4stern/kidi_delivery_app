from fastapi import APIRouter, HTTPException
from pydantic import BaseModel,Field
from typing import Optional


from ec_dal_counting_table import (
    get_row_counting_table,
    get_all_rows_counting_table,
    insert_row_counting_table,
    patch_counting_table,
    refresh_output_counting_table
)

counting_router = APIRouter(
    prefix="/counting_data",
    tags=["counting_data"]
)

class CountingData(BaseModel):
    output_number : float = Field(...,gt=0)
    cartoons_count : int = Field(default=0)
    bags_count : int = Field(default=0)
    note : Optional[str] = Field(default='')

class PatchCountingData(BaseModel):
    cartoons_count : Optional[int] = Field(default=None,ge=0)
    bags_count : Optional[int] = Field(default=None,ge=0)
    note : Optional[str] = Field(default='')


@counting_router.get("/")
def get_counting_data():
    output_data = get_all_rows_counting_table()
    if output_data is None:
        raise HTTPException(status_code=404, detail="טבלת הספירה לא נמצאה.")
    return {
        'status':'הפעולה הצליחה',
        'data': output_data
    }

@counting_router.get("/{counting_number}")
def get_counting_data_by_number(counting_number:int):
    output_row = get_row_counting_table(counting_number)
    if output_row is None:
        raise HTTPException(status_code=404, detail=f"לחנות {counting_number} אין ספירה שמורה.")

    return {
        'status':'הפעולה הצליחה',
        'data': output_row
    }

@counting_router.post("/in")
def insert_new_counting_row(counting_data:CountingData):
    inserted = insert_row_counting_table(store_number=counting_data.output_number,
                                 cartoons_count=counting_data.cartoons_count,
                                 bags_count=counting_data.bags_count,
                                 note=counting_data.note)
    if inserted is None:
        raise HTTPException(status_code=404, detail=f"שמירת הספירה של חנות {counting_data.output_number} נכשלה (ייתכן שכבר נספרה).")

    return {
        'status':'הפעולה הצליחה',
        'inserted_row': inserted
    }



@counting_router.patch("/patch/{counting_number}")
def patch_counting_data(counting_number:int,counting_data:PatchCountingData):
    patched_row = patch_counting_table(store_number=counting_number,
                                   cartoons_count=counting_data.cartoons_count,
                                    bags_count=counting_data.bags_count,
                                   note=counting_data.note)

    if patched_row == 0:
        raise HTTPException(status_code=404, detail="לא הוזן שום שינוי. מלא קרטונים, שקים או הערה.")

    if patched_row == 1:
        raise HTTPException(status_code=404, detail=f"לחנות {counting_number} אין ספירה שמורה.")

    if patched_row == 2:
        raise HTTPException(status_code=404, detail=f"עדכון הספירה של חנות {counting_number} נכשל.")

    return {
        'status':'הפעולה הצליחה',
        'updated_row': patched_row
    }

@counting_router.delete("/delete/table")
def reset_counting_table_data():
    deleted_table = refresh_output_counting_table()
    if not deleted_table:
        raise HTTPException(status_code=404, detail="טבלת הספירה כבר ריקה, אין מה למחוק.")

    return {
        'status':'הפעולה הצליחה',
        'details': "טבלת הספירה נמחקה בהצלחה."
    }


