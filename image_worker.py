# # image_worker.py
# import os
# import cv2
# import redis
# import time
# import json
# from pathlib import Path
# from PIL import Image
# from model import owl_model, owl_processor, DEVICE

# from face_detect.minor_detect import is_minor
# from meetup_detect.personal_details_detect import detect_personal_info
# from violance_detect.violation_detect import is_violence_detected
# from merged_owlvit_detector import run_merged_detection
# from nsfw.nsfw_detector import is_nsfw
# from alcohol_detect.detect_alcohol import is_alcohol_detected
# from smoking_detect.detect_smoking import is_smoking_detected
# from dynamic_update import dynamic_update
# from config import REDIS_HOST, REDIS_PORT, REDIS_DB, IMAGE_QUEUE, REDIS_BRPOP_TIMEOUT

# # -----------------------------
# # Redis
# # -----------------------------
# r = redis.Redis(
#     host=REDIS_HOST,
#     port=REDIS_PORT,
#     db=REDIS_DB,
#     decode_responses=True
# )

# # -----------------------------
# # BASE PATHS
# # -----------------------------
# POSSIBLE_BASE_PATHS = [
#     "/var/www/html/admin.fliqzworld.com/public/storage",
#     "/var/www/html/admin.fliqzworld.com/storage",
#     "/var/www/html/admin.fliqzworld.com/public_html/storage",
#     "D:/codex/bots/NSFW-DETECT-BOT/var/www/html/admin.fliqzworld.com/public/storage",
#     "C:/CodeX/fliqz-world-moderation",
#     "C:/Codex2/fliqz-world-moderation/fliqz-world-moderation"
# ]

# def get_valid_base_path():
#     """Auto-detect which base path exists."""
#     print("🔍 Checking possible base paths...")
#     for base in POSSIBLE_BASE_PATHS:
#         if os.path.exists(base):
#             print(f"✅ Using detected base path: {base}")
#             return base
#         else:
#             print(f"❌ Not found: {base}")
#     print("⚠️ No valid storage path found! Using default first one.")
#     return POSSIBLE_BASE_PATHS[0]

# SERVER_STORAGE_PATH = get_valid_base_path()

# def normalize_file_path(original_file: str) -> str:
#     """Convert relative upload paths to absolute filesystem paths."""
#     if not original_file:
#         return ""

#     clean_path = (
#         original_file.replace("\\\\", "/")
#         .replace("\\", "/")
#         .replace("\\/", "/")
#         .replace("//", "/")
#         .strip()
#         .lstrip("/")
#     )

#     print(f"🧭 Normalizing file path: {original_file} → {clean_path}")

#     for base in POSSIBLE_BASE_PATHS:
#         full_path = os.path.join(base, clean_path).replace("\\", "/")
#         if os.path.exists(full_path):
#             print(f"✅ Matched existing file path: {full_path}")
#             return full_path

#     fallback_path = os.path.join(SERVER_STORAGE_PATH, clean_path).replace("\\", "/")
#     print(f"⚠️ Fallback path used: {fallback_path}")
#     return fallback_path


# # -----------------------------
# # MEDIA EXTENSIONS
# # -----------------------------
# IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
# VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv"}

# def load_media(file_path):
#     ext = Path(file_path).suffix.lower()

#     if ext in IMAGE_EXT:
#         print("🖼️ Decoding image once in worker")
#         return Image.open(file_path).convert("RGB")

#     if ext in VIDEO_EXT:
#         print("🎞️ Extracting video frames once in worker")
#         cap = cv2.VideoCapture(file_path)
#         frames = []
#         frame_id = 0

#         while True:
#             ret, frame = cap.read()
#             if not ret:
#                 break
#             if frame_id % 20 == 0:
#                 frames.append(
#                     Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
#                 )
#             frame_id += 1

#         cap.release()
#         return frames

#     return None


# # -----------------------------
# # STATUS HELPER
# # -----------------------------
# def set_process_status(payload: dict, status: int):
#     """Update only ai_process_status field in DB."""
#     try:
#         success, result = dynamic_update(
#             payload=payload,
#             ai_process_status=status
#         )
#         print(f"📊 ai_process_status → {status} ({'✅' if success else '❌ ' + result})")
#     except Exception as e:
#         print(f"❌ Status update error: {e}")


# # =====================================================
# # PROCESS ONE REDIS MESSAGE
# # =====================================================
# def process_redis(payload: dict):

#     # 1. Map table name
#     payload["table_name"] = payload.get("table")

#     # 2. Primary key mapping
#     payload["primary_key"] = "id"
#     payload["key_value"] = payload.get("id")

#     # 3. Extract file path from nested data
#     data = payload.get("data", {})
#     payload["file_path"] = data.get("file")

#     # Safety checks
#     if not payload["table_name"] or not payload["key_value"]:
#         print("❌ Missing DB identifiers, skipping")
#         return

#     if not payload["file_path"]:
#         print("❌ No file in payload, skipping")
#         return

#     # File path normalization
#     original_file = payload["file_path"]
#     file_path = normalize_file_path(original_file)

#     print(f"\n🖼️ Processing file: {file_path}")

#     if not os.path.exists(file_path):
#         print("❌ File not found after normalization")
#         return

#     # ✅ STATUS → 2 (Processing started)
#     set_process_status(payload, 2)

#     # -----------------------------
#     # FLAGS (DEFAULT FALSE)
#     # -----------------------------
#     animal_detected = False
#     das_detected = False
#     minor_detected = False
#     personal_info_detected = False
#     nsfw_detected = None
#     violence_detected = False
#     alcohol_detected = False
#     smoking_detected = False
#     weapon_detected = False

#     # =====================================================
#     # 1️⃣ MINOR DETECTION
#     # =====================================================
#     try:
#         print("🔍 Checking for minors...")
#         minor_detected = is_minor(file_path)
#     except Exception as e:
#         print("Minor error:", e)

#     if minor_detected:
#         if nsfw_detected is None:
#             try:
#                 print("🔍 Minor detected → checking NSFW...")
#                 nsfw_detected = is_nsfw(file_path)
#             except Exception as e:
#                 print("NSFW error:", e)

#         if nsfw_detected:
#             print("⛔ Minor + NSFW → STOP")
#             # ✅ STATUS → 3 (Done - early exit)
#             success, status = dynamic_update(
#                 payload=payload,
#                 minor_detected=minor_detected,
#                 nsfw_detected=nsfw_detected,
#                 ai_process_status=3
#             )
#             print("✅ Detection complete.")
#             print(f"   Minor Detected: {minor_detected}")
#             print(f"   NSFW Detected: {nsfw_detected}")
#             print("💾 DB Update:", status if success else f"FAILED ({status})")
#             return

#     # =====================================================
#     # 2️⃣ PERSONAL INFO DETECTION
#     # =====================================================
#     try:
#         print("🔍 Checking for personal info...")
#         personal_info_detected = detect_personal_info(file_path)
#     except Exception as e:
#         print("PII error:", e)

#     if personal_info_detected:
#         print("⛔ Personal info detected → STOP")
#         # ✅ STATUS → 3 (Done - early exit)
#         success, status = dynamic_update(
#             payload=payload,
#             personal_info_detected=personal_info_detected,
#             ai_process_status=3
#         )
#         print("✅ Detection complete.")
#         print(f"   Personal Info Detected: {personal_info_detected}")
#         print(f"   NSFW Detected: {nsfw_detected}")
#         print("💾 DB Update:", status if success else f"FAILED ({status})")
#         return

#     # =====================================================
#     # 3️⃣ MERGED OWL DETECTION
#     # =====================================================
#     print("🔍 Running merged OWL detection...")

#     media = load_media(file_path)

#     if media is None:
#         print("❌ Unsupported media type")
#         return

#     merged = run_merged_detection(
#         media,
#         owl_model,
#         owl_processor,
#         DEVICE
#     )

#     animal_detected = merged["animal"]
#     weapon_detected = merged["weapon"]

#     if animal_detected:
#         if nsfw_detected is None:
#             try:
#                 print("🔍 Animal detected → checking NSFW...")
#                 nsfw_detected = is_nsfw(file_path)
#             except Exception as e:
#                 print("NSFW error:", e)

#         if nsfw_detected:
#             print("⛔ Animal + NSFW → STOP")
#             # ✅ STATUS → 3 (Done - early exit)
#             success, status = dynamic_update(
#                 payload=payload,
#                 animal_detected=animal_detected,
#                 weapon_detected=weapon_detected,
#                 nsfw_detected=nsfw_detected,
#                 ai_process_status=3
#             )
#             print("✅ Detection complete.")
#             print(f"   Animal Detected: {animal_detected}")
#             print(f"   Weapon Detected: {weapon_detected}")
#             print(f"   NSFW Detected: {nsfw_detected}")
#             print("💾 DB Update:", status if success else f"FAILED ({status})")
#             return

#     # =====================================================
#     # 4️⃣ VIOLENCE DETECTION
#     # =====================================================
#     try:
#         print("🔍 Checking for violence...")
#         violence_detected = is_violence_detected(file_path)
#     except Exception as e:
#         print("Violence error:", e)

#     # =====================================================
#     # 5️⃣ ALCOHOL DETECTION
#     # =====================================================
#     try:
#         print("🍺 Checking for alcohol...")
#         alcohol_detected = is_alcohol_detected(file_path)
#     except Exception as e:
#         print("Alcohol error:", e)

#     # =====================================================
#     # 6️⃣ SMOKING DETECTION
#     # =====================================================
#     try:
#         print("🚬 Checking for smoking...")
#         smoking_detected = is_smoking_detected(file_path)
#     except Exception as e:
#         print("Smoking error:", e)

#     # MAP TO DAS
#     das_detected = alcohol_detected or smoking_detected

#     # ENSURE NSFW WAS AT LEAST CHECKED ONCE
#     if nsfw_detected is None:
#         try:
#             print("🔍 Final NSFW check...")
#             nsfw_detected = is_nsfw(file_path)
#         except Exception as e:
#             print("NSFW error:", e)

#     print("✅ Detection complete.")
#     print(f"   Animal Detected: {animal_detected}")
#     print(f"   Alcohol Detected: {alcohol_detected}")
#     print(f"   Smoking Detected: {smoking_detected}")
#     print(f"   DAS (mapped): {das_detected}")
#     print(f"   Minor Detected: {minor_detected}")
#     print(f"   Personal Info Detected: {personal_info_detected}")
#     print(f"   NSFW Detected: {nsfw_detected}")
#     print(f"   Violence Detected: {violence_detected}")
#     print(f"   Weapon Detected: {weapon_detected}")

#     # =====================================================
#     # FINAL DB UPDATE — STATUS → 3 (Fully done)
#     # =====================================================
#     print("⌛ Updating DB")
#     success, status = dynamic_update(
#         payload=payload,
#         animal_detected=animal_detected,
#         das_detected=das_detected,
#         minor_detected=minor_detected,
#         personal_info_detected=personal_info_detected,
#         nsfw_detected=nsfw_detected,
#         violence_detected=violence_detected,
#         weapon_detected=weapon_detected,
#         ai_process_status=3        # ✅ STATUS → 3 (Fully done)
#     )

#     print("💾 DB Update:", status if success else f"FAILED ({status})")


# # =====================================================
# # WORKER LOOP
# # =====================================================
# def worker():
#     print("🚀 Media Moderation Worker started")
#     print("📥 Listening on:", IMAGE_QUEUE)

#     while True:
#         try:
#             item = r.brpop(IMAGE_QUEUE, timeout=REDIS_BRPOP_TIMEOUT)
#             if not item:
#                 time.sleep(0.1)
#                 continue

#             _, message = item

#             try:
#                 payload = json.loads(message)
#             except json.JSONDecodeError:
#                 print("⚠️ Invalid JSON")
#                 continue

#             process_redis(payload)

#         except Exception as e:
#             print("❌ Worker error:", e)
#             time.sleep(1)


# # -----------------------------
# # ENTRY
# # -----------------------------
# if __name__ == "__main__":
#     worker()
    
# #"{\"type\":\"attachment\",\"table\":\"attachments\",\"id\":\"a83edaf06cb94905ad6d9f20b9e7dfc9\",\"data\":
# # {\"file\":\"uploads\\/posts\\/images\\/17665066961999.jpg\",\"type\":\"images\",\"post_id\":512,\"user_id\":6}}"

# image_worker.py
import os
import cv2
import redis
import time
import json
from pathlib import Path
from PIL import Image
from model import owl_model, owl_processor, DEVICE

from face_detect.minor_detect import is_minor
from meetup_detect.personal_details_detect import detect_personal_info
from violance_detect.violation_detect import is_violence_detected
from merged_owlvit_detector import run_merged_detection
from nsfw.nsfw_detector import is_nsfw
from alcohol_detect.detect_alcohol import is_alcohol_detected
from smoking_detect.detect_smoking import is_smoking_detected
from dynamic_update import dynamic_update
from config import REDIS_HOST, REDIS_PORT, REDIS_DB, IMAGE_QUEUE, REDIS_BRPOP_TIMEOUT

# -----------------------------
# Redis
# -----------------------------
r = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    db=REDIS_DB,
    decode_responses=True
)

# -----------------------------
# BASE PATHS
# -----------------------------
POSSIBLE_BASE_PATHS = [
    "/var/www/html/admin.fliqzworld.com/public/storage",
    "/var/www/html/admin.fliqzworld.com/storage",
    "/var/www/html/admin.fliqzworld.com/public_html/storage",
    "D:/codex/bots/NSFW-DETECT-BOT/var/www/html/admin.fliqzworld.com/public/storage",
    "C:/CodeX/fliqz-world-moderation",
    "C:/Codex2/fliqz-world-moderation/fliqz-world-moderation",
    "/Volumes/Niladittya/tools/media/fliqz-world-moderation",
]

def get_valid_base_path():
    print("🔍 Checking possible base paths...")
    for base in POSSIBLE_BASE_PATHS:
        if os.path.exists(base):
            print(f"✅ Using detected base path: {base}")
            return base
        else:
            print(f"❌ Not found: {base}")
    print("⚠️ No valid storage path found! Using default first one.")
    return POSSIBLE_BASE_PATHS[0]

SERVER_STORAGE_PATH = get_valid_base_path()

def normalize_file_path(original_file: str) -> str:
    if not original_file:
        return ""

    clean_path = (
        original_file.replace("\\\\", "/")
        .replace("\\", "/")
        .replace("\\/", "/")
        .replace("//", "/")
        .strip()
        .lstrip("/")
    )

    print(f"🧭 Normalizing file path: {original_file} → {clean_path}")

    for base in POSSIBLE_BASE_PATHS:
        full_path = os.path.join(base, clean_path).replace("\\", "/")
        if os.path.exists(full_path):
            print(f"✅ Matched existing file path: {full_path}")
            return full_path

    fallback_path = os.path.join(SERVER_STORAGE_PATH, clean_path).replace("\\", "/")
    print(f"⚠️ Fallback path used: {fallback_path}")
    return fallback_path


def normalize_files(raw_file) -> list:
    """
    Accept either a single file string or a list of file strings.
    Always returns a list of strings.
    """
    if isinstance(raw_file, list):
        return raw_file
    if isinstance(raw_file, str):
        return [raw_file]
    return []


# -----------------------------
# MEDIA EXTENSIONS
# -----------------------------
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv"}

def load_media(file_path):
    ext = Path(file_path).suffix.lower()

    if ext in IMAGE_EXT:
        print("🖼️ Decoding image once in worker")
        return Image.open(file_path).convert("RGB")

    if ext in VIDEO_EXT:
        print("🎞️ Extracting video frames once in worker")
        cap = cv2.VideoCapture(file_path)
        frames = []
        frame_id = 0

        while True:
            ret, frame = cap.read()
            if not ret:
                break
            if frame_id % 20 == 0:
                frames.append(
                    Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                )
            frame_id += 1

        cap.release()
        return frames

    return None


# -----------------------------
# STATUS HELPER
# -----------------------------
def set_process_status(payload: dict, status: int):
    try:
        success, result = dynamic_update(
            payload=payload,
            ai_process_status=status
        )
        print(f"📊 ai_process_status → {status} ({'✅' if success else '❌ ' + result})")
    except Exception as e:
        print(f"❌ Status update error: {e}")


# =====================================================
# PROCESS A SINGLE FILE — returns dict of flags
# =====================================================
def process_single_file(file_path: str) -> dict:
    """
    Run all detections on one file.
    Returns a dict of boolean flags for that file.
    """
    flags = {
        "animal_detected": False,
        "das_detected": False,
        "minor_detected": False,
        "personal_info_detected": False,
        "nsfw_detected": False,
        "violence_detected": False,
        "alcohol_detected": False,
        "smoking_detected": False,
        "weapon_detected": False,
    }

    ext = Path(file_path).suffix.lower()
    if ext not in IMAGE_EXT and ext not in VIDEO_EXT:
        print(f"❌ Unsupported file type: {ext}")
        return flags

    # ── 1. MINOR ──────────────────────────────────────
    try:
        print("🔍 Checking for minors...")
        flags["minor_detected"] = is_minor(file_path)
    except Exception as e:
        print("Minor error:", e)

    if flags["minor_detected"]:
        try:
            print("🔍 Minor detected → checking NSFW...")
            flags["nsfw_detected"] = is_nsfw(file_path)
        except Exception as e:
            print("NSFW error:", e)

        if flags["nsfw_detected"]:
            print("⛔ Minor + NSFW → skipping rest of checks for this file")
            return flags

    # ── 2. PERSONAL INFO ──────────────────────────────
    try:
        print("🔍 Checking for personal info...")
        flags["personal_info_detected"] = detect_personal_info(file_path)
    except Exception as e:
        print("PII error:", e)

    if flags["personal_info_detected"]:
        print("⛔ Personal info detected → skipping rest of checks for this file")
        return flags

    # ── 3. OWL DETECTION ──────────────────────────────
    print("🔍 Running merged OWL detection...")
    media = load_media(file_path)

    if media is None:
        print("❌ Could not load media")
        return flags

    merged = run_merged_detection(media, owl_model, owl_processor, DEVICE)
    flags["animal_detected"] = merged["animal"]
    flags["weapon_detected"] = merged["weapon"]

    if flags["animal_detected"]:
        try:
            print("🔍 Animal detected → checking NSFW...")
            flags["nsfw_detected"] = is_nsfw(file_path)
        except Exception as e:
            print("NSFW error:", e)

        if flags["nsfw_detected"]:
            print("⛔ Animal + NSFW → skipping rest of checks for this file")
            return flags

    # ── 4. VIOLENCE ───────────────────────────────────
    try:
        print("🔍 Checking for violence...")
        flags["violence_detected"] = is_violence_detected(file_path)
    except Exception as e:
        print("Violence error:", e)

    # ── 5. ALCOHOL ────────────────────────────────────
    try:
        print("🍺 Checking for alcohol...")
        flags["alcohol_detected"] = is_alcohol_detected(file_path)
    except Exception as e:
        print("Alcohol error:", e)

    # ── 6. SMOKING ────────────────────────────────────
    try:
        print("🚬 Checking for smoking...")
        flags["smoking_detected"] = is_smoking_detected(file_path)
    except Exception as e:
        print("Smoking error:", e)

    # ── 7. FINAL NSFW (if not checked yet) ────────────
    if not flags["nsfw_detected"]:
        try:
            print("🔍 Final NSFW check...")
            flags["nsfw_detected"] = is_nsfw(file_path)
        except Exception as e:
            print("NSFW error:", e)

    return flags


# =====================================================
# PROCESS ONE REDIS MESSAGE (handles single or multi file)
# =====================================================
def process_redis(payload: dict):

    payload["table_name"] = payload.get("table")
    payload["primary_key"] = "id"
    payload["key_value"] = payload.get("id")

    data = payload.get("data", {})

    if not payload["table_name"] or not payload["key_value"]:
        print("❌ Missing DB identifiers, skipping")
        return

    raw_file = data.get("file")
    if not raw_file:
        print("❌ No file in payload, skipping")
        return

    # Normalize to list (handles both string and array)
    file_list = normalize_files(raw_file)
    if not file_list:
        print("❌ Empty file list, skipping")
        return

    print(f"\n📋 Total files to process: {len(file_list)}")

    # ✅ STATUS → 2 (Processing started — set ONCE before all files)
    set_process_status(payload, 2)

    # Aggregated flags across all files (OR logic)
    aggregated = {
        "animal_detected": False,
        "das_detected": False,
        "minor_detected": False,
        "personal_info_detected": False,
        "nsfw_detected": False,
        "violence_detected": False,
        "alcohol_detected": False,
        "smoking_detected": False,
        "weapon_detected": False,
    }

    for idx, file_rel in enumerate(file_list):
        print(f"\n🖼️ [{idx + 1}/{len(file_list)}] Processing: {file_rel}")

        file_path = normalize_file_path(file_rel)

        if not os.path.exists(file_path):
            print(f"❌ File not found: {file_path}, skipping")
            continue

        flags = process_single_file(file_path)

        # Merge flags — once True, stays True
        for key in aggregated:
            if key in flags:
                aggregated[key] = aggregated[key] or flags[key]

    # Map alcohol/smoking → das
    aggregated["das_detected"] = (
        aggregated["alcohol_detected"] or aggregated["smoking_detected"]
    )

    print("\n✅ All files processed. Aggregated results:")
    for k, v in aggregated.items():
        print(f"   {k}: {v}")

    # ✅ STATUS → 3 (Fully done — set ONCE after all files)
    print("⌛ Updating DB")
    success, status = dynamic_update(
        payload=payload,
        animal_detected=aggregated["animal_detected"],
        das_detected=aggregated["das_detected"],
        minor_detected=aggregated["minor_detected"],
        personal_info_detected=aggregated["personal_info_detected"],
        nsfw_detected=aggregated["nsfw_detected"],
        violence_detected=aggregated["violence_detected"],
        weapon_detected=aggregated["weapon_detected"],
        ai_process_status=3
    )

    print("💾 DB Update:", status if success else f"FAILED ({status})")


# =====================================================
# WORKER LOOP
# =====================================================
def worker():
    print("🚀 Media Moderation Worker started")
    print("📥 Listening on:", IMAGE_QUEUE)

    while True:
        try:
            item = r.brpop(IMAGE_QUEUE, timeout=REDIS_BRPOP_TIMEOUT)
            if not item:
                time.sleep(0.1)
                continue

            _, message = item

            try:
                payload = json.loads(message)
            except json.JSONDecodeError:
                print("⚠️ Invalid JSON")
                continue

            process_redis(payload)

        except Exception as e:
            print("❌ Worker error:", e)
            time.sleep(1)


# -----------------------------
# ENTRY
# -----------------------------
if __name__ == "__main__":
    worker()