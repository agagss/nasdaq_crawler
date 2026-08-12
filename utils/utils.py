from loguru import logger
from functools import wraps
from pathlib import Path
import subprocess
import os
import time
from typing import Callable
import queue
import threading 
from tqdm import tqdm
import pandas as pd
import traceback
from typing import Type
import math
from decimal import Decimal, InvalidOperation
from datetime import date
from concurrent.futures import ThreadPoolExecutor, as_completed

from django.shortcuts import redirect
from django.db.models import Model
from django.templatetags.static import static

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_NAME = os.path.basename(APP_DIR)

#decorate---
def redirect_post(redirect_url_name):
    """
    A decorator that redirects after a POST request to avoid form re-submission.
    Useful for implementing Post-Redirect-Get pattern.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            response = view_func(request, *args, **kwargs)
            if request.method == 'POST' and isinstance(response, dict):
                # Return context dict → assume success or error → redirect
                return redirect(redirect_url_name)
            return response
        return _wrapped_view
    return decorator

def record_exe_time(func):
    def wrapper(*args, **kwargs):
        start_time = time.time()  # Capture start time
        result = func(*args, **kwargs)  # Call the function
        end_time = time.time()  # Capture end time
        execution_duration = end_time - start_time  # Calculate execution time
        print(f"Execution time of {func.__name__}: {execution_duration:.6f} seconds")
        return result  # Return the result of the original function
    return wrapper



# concurrency---
class StopSignal:
    """Return an instance of this from `f` to signal all other threads to stop."""
    def __init__(self, value):
        self.value = value


import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm

class MultiThreadWrapper:
    def __init__(self, f, input_list, max_threads=8, one_stop_all=False):
        self.f = f
        self.input_list = input_list
        self.max_threads = max_threads
        self.one_stop_all = one_stop_all
        self.stop_event = threading.Event()  # shared flag all workers can check

    def run(self):
        n = len(self.input_list)
        results = [None] * n
        stopped_result = None
        stopped = False

        with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
            # pass stop_event into f so it can check it and exit early
            futures = {
                executor.submit(self.f, item, self.stop_event): i
                for i, item in enumerate(self.input_list)
            }

            with tqdm(total=n, desc="Processing") as pbar:
                for future in as_completed(futures):
                    idx = futures[future]
                    result = future.result()
                    results[idx] = result
                    pbar.update(1)

                    if self.one_stop_all and isinstance(result, StopSignal):
                        stopped = True
                        stopped_result = result.value

                        # 1. cancel futures still queued (not yet started)
                        for f_ in futures:
                            f_.cancel()

                        # 2. tell already-RUNNING threads to bail out ASAP
                        self.stop_event.set()

                        break  # stop waiting on more results

        if stopped:
            return stopped_result
        return results



#data cleasing---
def clean_nan_to_none(df):
    '''
    onvert every NaN (and NaT, None) to None across an entire DataFrame — regardless of column dtype
    '''
    df = df.astype(object)
    df = df.where(pd.notna(df), None)
    return df

def not_number(x):
        '''
        check if x isn't a number
        '''
        try: 
            float(x)
            return False
        except ValueError:
            return True



# log ---
def initalize_logger():
    MainPath = Path(os.path.realpath(__file__)).parent.parent
    logger.add('{}\\log.log'.format(MainPath), rotation='1 MB')


# style ---
plotly_bg_img = static(f'{APP_NAME}/img/plotly_bg.png')
def apply_plotly_background(fig, img_source=plotly_bg_img, cell_opacity=0.85):
    fig.update_layout(
        images=[dict(
            source=img_source,
            xref="paper", yref="paper",
            x=0, y=1, sizex=1, sizey=1,
            xanchor="left", yanchor="top",
            sizing="stretch",
            layer="below",
        )],
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )

    for trace in fig.data:
        if trace.type == "heatmap":
            trace.opacity = cell_opacity

    return fig

# misc ---
def is_service_running(service_name):
    result = subprocess.run(
        ["sc", "query", service_name],
        capture_output=True,
        text=True
    )
    return "RUNNING" in result.stdout



''' sql related utils '''
def update_sql_table(model: Type[Model], data: list[dict]|pd.DataFrame|None, force_update: bool):
 
    assert type(data) in [list, pd.DataFrame] or data is None, "Data must be a list of dicts or a pandas DataFrame."
    assert all(isinstance(item, dict) for item in data) if type(data) == list else True, "If data is a list, all items must be dicts."
    
    try:
        if data is None or len(data) == 0:
            return
        
        update_conflict = False
        if force_update:
            update_conflict = True

        update_fields = [f.name for f in model._meta.concrete_fields if not f.primary_key]

        if type(data) == list and all(isinstance(item, dict) for item in data):
            model.objects.bulk_create(
                [model(**row) for row in data],
                ignore_conflicts= not update_conflict,
                update_conflicts= update_conflict,
                update_fields= update_fields,
            )

        elif type(data) == pd.DataFrame:
            model.objects.bulk_create(
            [model(**row) for row in data.to_dict(orient='records')],
            ignore_conflicts= not update_conflict,
            update_conflicts= update_conflict,
            update_fields= update_fields,
        )

    except Exception as e:
        logger.error(f"Error updating {model.__name__} table: {e}\n{traceback.format_exc()}")
        raise


def delete_sql_rows_before_today(model: Type[Model], date_column: str):
    """
    Delete rows where the specified date column is earlier than today.

    Parameters
    ----------
    model : Django Model
        Model to delete rows from.
    date_column : str
        Name of the DateField or DateTimeField.
    """
    try:
        assert hasattr(model, date_column), f"{model.__name__} has no field '{date_column}'."

        deleted_count, _ = model.objects.filter(
            **{f"{date_column}__lt": date.today()}
        ).delete()


    except Exception as e:
        logger.error(f"Error deleting rows from {model.__name__}: {e}\n{traceback.format_exc()}")
        raise 

