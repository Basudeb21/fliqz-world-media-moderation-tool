# # dynamic_update.py
# from datetime import datetime
# from sqlalchemy import select, update, insert
# from database import get_db
# from dynamic_table_loader import get_dynamic_table

# def dynamic_update(payload: dict, animal_detected=False, das_detected=False, minor_detected=False, personal_info_detected=False, nsfw_detected=False, violence_detected=False, weapon_detected=False, ai_process_status=None):
#     """
#     Generic UPSERT based on table_name, primary_key, key_value.
#     Works for ANY table.
#     """
#     table_name = payload["table_name"]
#     pk_name = payload["primary_key"]
#     pk_value = payload["key_value"] 

#     # Dynamically load table
#     table = get_dynamic_table(table_name)

#     db = next(get_db())
#     now = datetime.now()

#     try:
#         # 1. Check if row exists
#         stmt = select(table).where(table.c[pk_name] == pk_value)
#         existing = db.execute(stmt).fetchone()

#         # 2. If row exists → UPDATE
#         if existing:
#             update_data = {
#                 k: v for k, v in payload.items()
#                 if k not in ["table_name", "primary_key", "key_value"]
#                 and k in table.c
#             }
#             if "updated_at" in table.c:
#                 update_data["updated_at"] = now

#             # Add moderation flags to update_data if columns exist
#             if "animal_detected" in table.c:
#                 update_data["animal_detected"] = 1 if animal_detected else 0

#             if "is_das_detected" in table.c:
#                 update_data["is_das_detected"] = 1 if das_detected else 0

#             if "minor_detected" in table.c:
#                 update_data["minor_detected"] = 1 if minor_detected else 0

#             if "is_personal_details_detected" in table.c:
#                 update_data["is_personal_details_detected"] = 1 if personal_info_detected else 0

#             if "nsfw_detected" in table.c:
#                 update_data["nsfw_detected"] = 1 if nsfw_detected else 0

#             if "violance_detected" in table.c:
#                 update_data["violance_detected"] = 1 if violence_detected else 0

#             if "is_weapon_detected" in table.c:
#                 update_data["is_weapon_detected"] = 1 if weapon_detected else 0

#             # -----------------------------
#             # AI PROCESS STATUS
#             # -----------------------------
#             if ai_process_status is not None and "ai_process_status" in table.c:
#                 update_data["ai_process_status"] = ai_process_status

#             # -----------------------------
#             # BLOCKING LOGIC
#             # -----------------------------
#             is_blocked = 0

#             if (
#                 minor_detected or
#                 personal_info_detected or
#                 animal_detected or
#                 violence_detected or
#                 das_detected or
#                 weapon_detected
#             ):
#                 is_blocked = 1

#             if "is_blocked" in table.c:
#                 update_data["is_blocked"] = is_blocked

#             stmt = (
#                 update(table)
#                 .where(table.c[pk_name] == pk_value)
#                 .values(update_data)
#             )

#             db.execute(stmt)
#             db.commit()
#             return True, "updated"

#         else:
#             return False, "row_not_found"

#     except Exception as e:
#         db.rollback()
#         return False, str(e)

# dynamic_update.py

from datetime import datetime
from sqlalchemy import select, update
from database import get_db
from dynamic_table_loader import get_dynamic_table


def dynamic_update(
    payload: dict,
    animal_detected=False,
    das_detected=False,
    minor_detected=False,
    personal_info_detected=False,
    nsfw_detected=False,
    violence_detected=False,
    weapon_detected=False,
    ai_process_status=None
):
    """
    Generic UPDATE based on table_name, primary_key, key_value.
    Works for ANY table.
    """

    table_name = payload["table_name"]
    pk_name = payload["primary_key"]
    pk_value = payload["key_value"]

    table = get_dynamic_table(table_name)

    db = next(get_db())
    now = datetime.now()

    try:
        stmt = select(table).where(table.c[pk_name] == pk_value)
        existing = db.execute(stmt).fetchone()

        if not existing:
            return False, "row_not_found"

        update_data = {
            k: v
            for k, v in payload.items()
            if k not in ["table_name", "primary_key", "key_value"]
            and k in table.c
        }

        # timestamps
        if "updated_at" in table.c:
            update_data["updated_at"] = now

        # moderation flags
        column_mapping = {
            "animal_detected": animal_detected,
            "is_das_detected": das_detected,
            "minor_detected": minor_detected,
            "is_personal_details_detected": personal_info_detected,
            "nsfw_detected": nsfw_detected,
            "violance_detected": violence_detected,
            "is_weapon_detected": weapon_detected,
        }

        for column, value in column_mapping.items():
            if column in table.c:
                update_data[column] = 1 if value else 0

        # ai status
        if (
            ai_process_status is not None
            and "ai_process_status" in table.c
        ):
            update_data["ai_process_status"] = ai_process_status

        # block logic
        is_blocked = any([
            minor_detected,
            personal_info_detected,
            animal_detected,
            violence_detected,
            das_detected,
            weapon_detected
        ])

        if "is_blocked" in table.c:
            update_data["is_blocked"] = 1 if is_blocked else 0

        stmt = (
            update(table)
            .where(table.c[pk_name] == pk_value)
            .values(update_data)
        )

        db.execute(stmt)
        db.commit()

        return True, "updated"

    except Exception as e:
        db.rollback()
        return False, str(e)

    finally:
        db.close()