import os
from pathlib import Path
from typing import Tuple
import pandas as pd
from a_dal_stores import (
    get_store
)
from a_dal_stores import (
    get_store_table
)
from c_dal_drivers import (
    get_cartoons_count,
    get_max_cartoons,
    get_available_drivers,
    patch_driver,
    update_driver_count,
    update_driver_available_not
)

from d_dal_points import (
    get_dist_point,
    rows_exists
)

from e_dal_output_table import (
    get_current_day,
    get_all_rows_output,
    update_output_number,
    update_output_count_driver_null,
    clear_output_driver
)

from e_router_output_table import (
    PatchOutputData,
    OutputData,
    patch_output_data,
    insert_new_output_row
)
from eb_router_output_table_two import (
    OutputDataTwo,
    PatchOutputDataTwo,
    UpdateOutputDataId,
    update_output_data_two_by_number,
    insert_new_output_two_row
)
from eb_dal_output_table_two import (
    get_all_rows_output_two,
    get_row_output_two,
    insert_row_output_two
)

BASE_DIR = os.getcwd()
REPORTS_DIR_PATH = Path(BASE_DIR,'distribution_reports')

def counting_confirmation(dataframe: pd.DataFrame):
    for i in dataframe.index:

        store_number = int(dataframe.loc[i,'store_numbers'])
        store_count = int(dataframe.loc[i,'cartoons_count'])
        note = dataframe.loc[i,'note']

        patched_row = update_output_count_driver_null(st_number=store_number,
                                                      count=store_count,
                                                      note=note if note is not None else '')

        if patched_row is None:
            print(f"Not such store number: {store_number}")
            return False

    return True

def convert_output_table_to_df():
    rows = get_all_rows_output()
    if not rows:
        return None

    dataframe = pd.DataFrame(rows)
    return dataframe

def extract_nan_stores(dataframe: pd.DataFrame)-> Tuple[pd.DataFrame | None, pd.DataFrame | None]:
    not_nan_values = dataframe[dataframe['driver_id'].notna()].copy().sort_values(by=['cartoons_count'],ascending=False).reset_index(drop=True)
    nan_values = dataframe[dataframe['driver_id'].isna()].copy().sort_values(by=['cartoons_count'],ascending=False).reset_index(drop=True)

    if len(nan_values)==0:
        return None,None
    return nan_values,not_nan_values
def approve_driver_count(d_id:int ,count:int ,point:float) -> bool | None :
    cartoons_count_driver = get_cartoons_count(d_id)

    max_cartoons_per_driver = get_max_cartoons(d_id)

    if max_cartoons_per_driver is None or cartoons_count_driver is None:
        print('Not such driver')
        return None

    if max_cartoons_per_driver < (count + cartoons_count_driver):
        poss_cartoons = max_cartoons_per_driver - cartoons_count_driver

        data_output_unuse = OutputDataTwo(output_number=point,
                                            output_count=count - poss_cartoons,
                                            driver_id=None,
                                            note='')

        insert_new_output_two_row(data_output_unuse)

        update_driver_count(d_id=d_id,
                     d_cartoons_count=poss_cartoons)

        update_output_number(st_number=point,
                             count=poss_cartoons,
                             d_id=d_id)

        update_driver_available_not(d_id,'un_available')
        return True

    return False

def allocation_division_distribution_points(dataframe: pd.DataFrame) -> pd.DataFrame | None :
    unfilled_df, filled_df = extract_nan_stores(dataframe)
    if unfilled_df is None:
        print('No unfilled data')
        return None

    today = str(get_current_day())

    for i in unfilled_df.index:
        store_number = int(unfilled_df.loc[i,'store_numbers'])
        store_count = int(unfilled_df.loc[i,'cartoons_count'])
        note = unfilled_df.loc[i,'note']

        point = get_dist_point(today, store_number)
        if point is None or point['driver_id'] is None:
            print(f'no driver point today for store {store_number}')
            clear_output_driver(store_number, store_count)
            continue

        driver_id = int(point['driver_id'])
        available_ids = [d['driver_id'] for d in (get_available_drivers() or [])]

        if driver_id not in available_ids:          # un_available -> NaN, always
            print(f'driver {driver_id} not in available drivers')
            clear_output_driver(store_number, store_count)
            continue

        approved_driver = approve_driver_count(d_id=driver_id, count=store_count, point=store_number)
        if approved_driver:
            print("approved_driver -- checked")
            continue                                # driver filled up, remainder already NaN

        patched_row = patch_output_data(output_number=store_number,
                                        output_data=PatchOutputData(output_count=store_count,
                                                                    driver_id=driver_id,
                                                                    note=note if note else ''))['updated_row']

        up = update_driver_count(d_id=driver_id, d_cartoons_count=store_count)
        if not up:
            raise ValueError('Driver count failed to update')

        unfilled_df.loc[i, "driver_id"] = int(patched_row["driver_id"])
        unfilled_df.loc[i, "driver_name"] = str(patched_row["driver_name"])
        unfilled_df.loc[i, "note"] = str(patched_row["note"])


    return pd.concat([filled_df, unfilled_df], ignore_index=True)

def merged_output_tables():
    """output_data + output_data_two as one DataFrame.
    A store that has no driver in output_data and was moved
    to output_data_two is shown only once.
    """

    data1 = pd.DataFrame(get_all_rows_output() or [])

    data2 = (
        pd.DataFrame(get_all_rows_output_two() or [])
        if rows_exists("output_data_two")
        else pd.DataFrame()
    )

    if not data1.empty and not data2.empty:
        moved = (
            data1['driver_id'].isna()
            & data1['store_number'].isin(data2['store_number'])
        )
        data1 = data1[~moved]

    if not data1.empty:
        data1.insert(0, 'source', 'output_data')

    if not data2.empty:
        data2.insert(0, 'source', 'output_data_two')

    combined = pd.concat(
        [d for d in (data1, data2) if not d.empty],
        ignore_index=True
    )

    if combined.empty:
        return combined

    combined.insert(5, 'driver_total_store_count', '')

    combined['driver_total_store_count'] = combined.groupby('driver_id')['store_count'].transform('sum')

    return combined.sort_values(by=['store_number', 'source'], kind='stable').reset_index(drop=True).fillna('')

def export_excel():
    if not REPORTS_DIR_PATH.exists():
        REPORTS_DIR_PATH.mkdir()

    files = [f for f in REPORTS_DIR_PATH.iterdir() if f.is_file()]

    file_number_str = len(files) + 1

    base_file_path = Path(REPORTS_DIR_PATH, f"distribution_report_{file_number_str}.xlsx")

    dataframe = merged_output_tables()

    dataframe = dataframe.sort_values(by=['driver_name','store_count'],na_position='last',ignore_index=True)

    dataframe.insert(2, 'store_name', '')

    stores_dict = { store['store_number']  :  store['store_name'] for store in get_store_table() }

    dataframe['store_name'] = (dataframe['store_number'].map(stores_dict).str.replace('_', ' ', regex=False))

    dataframe = dataframe.drop(columns=['source','driver_id']).sort_values(by=['driver_name','store_count'],na_position='last',ignore_index=True)
    dataframe = dataframe.rename(columns={
    'store_number': 'מספר חנות',
    'store_name': 'שם חנות',
    'store_count': 'מספר קרטונים',
    'driver_name': 'שם נהג',
    'note': 'הערה',
    'driver_total_store_count': 'סך-הכל'
    })

    dataframe.to_excel(base_file_path, index=False,na_rep='')
    return base_file_path

def insert_to_output_two_all_null() -> int | None :
    """Runs after 'confirm and continue' (counting + allocation).
    Every output_data row that still has no driver (driver_id NULL) is inserted into output_data_two.
    Returns how many rows were inserted (None when output_data is empty)."""
    rows = get_all_rows_output()
    if not rows:
        return None

    dataframe = pd.DataFrame(rows)          # columns: store_number, store_count, driver_id, driver_name
    nan_values = (dataframe[dataframe['driver_id'].isna()]
                  .sort_values(by=['store_count'], ascending=False)
                  .reset_index(drop=True))

    inserted = 0
    for i in nan_values.index:
        st_number = float(nan_values.loc[i, 'store_number'])
        count = int(nan_values.loc[i, 'store_count'])

        if get_row_output_two(st_number) is not None:   # already there (e.g. confirm pressed twice)
            continue

        result = insert_row_output_two(store_number=st_number, store_count=count, driver_id=None,note=None)
        if isinstance(result, dict):
            inserted += 1
        else:
            print(f'store {st_number} was not inserted to output_data_two (code {result})')
    return inserted
def driver_name_to_hebrow(name:str)->str:
    drivers_dict = {
        "moshe": "משה",
        "leonid": "לאוניד",
        "uriel": "אוריאל",
        "ishay": "ישי",
        "nobody": "אף_אחד"
    }
    if name in drivers_dict.keys():
        return drivers_dict[name]
    return name


# df_dict ={'store_numbers': [3,23,30,31],
#           'cartoons_count': [120,54,12,72],
#           'driver_id': [None,None,None,None],
#           'driver_name': [None,None,None,None]}
#
# df = pd.DataFrame(df_dict)

# print(first_allocation_division_distribution_points(df))
# print(get_dist_point(get_current_day(),3))
# print(get_dist_point(get_current_day(),31))
# print(get_all_rows_output())
#
# print(get_driver(2))
#
# print(get_available_drivers())
## Physical print file_path
# # # # os.startfile(file_path, "print")