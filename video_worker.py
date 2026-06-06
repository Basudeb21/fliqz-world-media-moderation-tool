# import os
# import cv2
# import redis
# import time
# import json
# from pathlib import Path
# from PIL import Image

# from model import owl_model, owl_processor, DEVICE
# from merged_owlvit_detector import run_merged_detection

# from face_detect.minor_detect import is_minor
# from meetup_detect.personal_details_detect import detect_personal_info
# from violance_detect.violation_detect import is_violence_detected
# from alcohol_detect.detect_alcohol import is_alcohol_detected
# from smoking_detect.detect_smoking import is_smoking_detected
# from nsfw.nsfw_detector import is_nsfw

# from dynamic_update import dynamic_update
# from config import REDIS_HOST, REDIS_PORT, REDIS_DB, VIDEO_QUEUE, REDIS_BRPOP_TIMEOUT


# # =====================================================
# # REDIS
# # =====================================================
# print("[INIT] Connecting to Redis...")
# r = redis.Redis(
#     host=REDIS_HOST,
#     port=REDIS_PORT,
#     db=REDIS_DB,
#     decode_responses=True
# )
# print("[INIT] Redis connected")


# # =====================================================
# # PATH HANDLING
# # =====================================================
# POSSIBLE_BASE_PATHS = [
#     os.getcwd(), 
#     "/var/www/html/admin.fliqzworld.com/public/storage",
#     "/var/www/html/admin.fliqzworld.com/storage",
#     "/var/www/html/admin.fliqzworld.com/public_html/storage",
#     "D:/codex/bots/NSFW-DETECT-BOT/var/www/html/admin.fliqzworld.com/public/storage",
#     "C:/CodeX/fliqz-world-moderation"
# ]

# def get_valid_base_path():
#     for base in POSSIBLE_BASE_PATHS:
#         if os.path.exists(base):
#             print(f"[PATH] Using base path: {base}")
#             return base
#     print("[PATH] Using fallback base path")
#     return POSSIBLE_BASE_PATHS[0]

# SERVER_STORAGE_PATH = get_valid_base_path()

# def normalize_file_path(original_file: str) -> str:
#     print(f"[PATH] Normalizing file path: {original_file}")
#     clean_path = (
#         original_file.replace("\\", "/")
#         .replace("//", "/")
#         .strip()
#         .lstrip("/")
#     )

#     for base in POSSIBLE_BASE_PATHS:
#         full_path = os.path.join(base, clean_path).replace("\\", "/")
#         if os.path.exists(full_path):
#             print(f"[PATH] Resolved path: {full_path}")
#             return full_path

#     fallback = os.path.join(SERVER_STORAGE_PATH, clean_path).replace("\\", "/")
#     print(f"[PATH] Using fallback path: {fallback}")
#     return fallback


# # =====================================================
# # MEDIA TYPES
# # =====================================================
# IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
# VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv"}


# # =====================================================
# # STATUS HELPER
# # =====================================================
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
# # KEYFRAME EXTRACTION
# # =====================================================
# def extract_candidate_frames(
#     video_path: str,
#     max_frames: int = 12,
#     scene_threshold: float = 25.0
# ):
#     print(f"[VIDEO] Opening video for keyframe extraction: {video_path}")
#     cap = cv2.VideoCapture(video_path)

#     prev_gray = None
#     candidates = []
#     frame_idx = 0

#     while cap.isOpened():
#         ret, frame = cap.read()
#         if not ret:
#             break

#         frame_idx += 1
#         gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

#         if prev_gray is not None:
#             diff = cv2.absdiff(gray, prev_gray)
#             score = diff.mean()

#             if score > scene_threshold:
#                 print(f"[KEYFRAME] Scene change at frame {frame_idx} (score={score:.2f})")
#                 candidates.append(frame)

#         prev_gray = gray

#         if len(candidates) >= max_frames:
#             print("[KEYFRAME] Reached max candidate frames")
#             break

#     cap.release()

#     # fallback
#     if not candidates:
#         print("[KEYFRAME] No scene changes detected, using fallback frame")
#         cap = cv2.VideoCapture(video_path)
#         ret, frame = cap.read()
#         if ret:
#             candidates.append(frame)
#         cap.release()

#     print(f"[KEYFRAME] Selected {len(candidates)} candidate frames")
#     return candidates[:max_frames]


# # =====================================================
# # VIDEO OWL WITH VOTING
# # =====================================================
# def run_video_with_voting(
#     video_path: str,
#     min_hits: int = 3,
#     min_ratio: float = 0.667
# ):
#     print("[VIDEO] Starting video moderation pipeline")
#     frames = extract_candidate_frames(video_path)

#     total_frames = len(frames)
#     print(f"[VIDEO] Total frames checked: {total_frames}")

#     label_hits = {
#         "animal": 0,
#         "nsfw": 0,
#         "weapon": 0
#     }

#     for idx, frame in enumerate(frames):
#         print(f"[OWL] Running OWL on frame {idx + 1}/{total_frames}")

#         image = Image.fromarray(
#             cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
#         )

#         result = run_merged_detection(
#             image,
#             owl_model,
#             owl_processor,
#             DEVICE
#         )

#         print("[DEBUG] OWL raw result:", result)

#         for label in label_hits:
#             if result.get(label):
#                 label_hits[label] += 1
#                 print(f"[VOTE] {label} hit → {label_hits[label]}")

#     # -------------------------------------------------
#     # FINAL DECISION (ABSOLUTE HITS OR PERCENTAGE)
#     # -------------------------------------------------
#     label_final = {}

#     for label, hits in label_hits.items():
#         ratio = hits / total_frames if total_frames > 0 else 0

#         label_final[label] = (
#             hits >= min_hits or ratio >= min_ratio
#         )

#         print(
#             f"[FINAL] {label.upper()} → "
#             f"hits={hits}, ratio={ratio:.2%}, result={label_final[label]}"
#         )

#     print("[VIDEO] OWL voting completed")
#     return label_final


# # =====================================================
# # PROCESS REDIS MESSAGE
# # =====================================================
# def process_redis(payload: dict):
#     print("\n[WORKER] New moderation task")

#     payload["table_name"] = payload.get("table")
#     payload["primary_key"] = "id"
#     payload["key_value"] = payload.get("id")

#     file_rel = payload.get("data", {}).get("file")
#     if not file_rel:
#         print("[SKIP] No file path")
#         return

#     file_path = normalize_file_path(file_rel)
#     if not os.path.exists(file_path):
#         print("[SKIP] File not found:", file_path)
#         return

#     ext = Path(file_path).suffix.lower()
#     print("[FILE]", file_path)

#     # ✅ STATUS → 2 (Processing started)
#     set_process_status(payload, 2)

#     # -----------------------------
#     # FLAGS
#     # -----------------------------
#     animal_detected = False
#     das_detected = False
#     alcohol_detected = False
#     smoking_detected = False
#     weapon_detected = False
#     minor_detected = False
#     personal_info_detected = False
#     violence_detected = False
#     nsfw_detected = None

#     # =====================================================
#     # 1️⃣ MINOR
#     # =====================================================
#     try:
#         minor_detected = is_minor(file_path)
#         print("[CHECK] Minor:", minor_detected)
#     except Exception as e:
#         print("[ERROR] Minor:", e)

#     if minor_detected:
#         if nsfw_detected is None:
#             nsfw_detected = is_nsfw(file_path)
#             print("[CHECK] NSFW (minor):", nsfw_detected)

#         if nsfw_detected:
#             print("[STOP] Child + NSFW")
#             # ✅ STATUS → 3 (Done - early exit)
#             success, status = dynamic_update(
#                 payload=payload,
#                 minor_detected=minor_detected,
#                 nsfw_detected=nsfw_detected,
#                 ai_process_status=3
#             )
#             print("[DB RESULT]", status if success else f"FAILED ({status})")
#             return

#     # =====================================================
#     # 2️⃣ PII
#     # =====================================================
#     try:
#         personal_info_detected = detect_personal_info(file_path)
#         print("[CHECK] PII:", personal_info_detected)
#     except Exception as e:
#         print("[ERROR] PII:", e)

#     if personal_info_detected:
#         print("[STOP] Personal Info")
#         # ✅ STATUS → 3 (Done - early exit)
#         success, status = dynamic_update(
#             payload=payload,
#             personal_info_detected=personal_info_detected,
#             ai_process_status=3
#         )
#         print("[DB RESULT]", status if success else f"FAILED ({status})")
#         return

#     # =====================================================
#     # 3️⃣ OWL (VIDEO)
#     # =====================================================
#     if ext in VIDEO_EXT:
#         merged = run_video_with_voting(file_path)
#     else:
#         print("[SKIP] Unsupported type")
#         return

#     animal_detected = merged["animal"]
#     weapon_detected = merged["weapon"]

#     print("[OWL RESULT]", {
#         "animal": animal_detected,
#         "weapon": weapon_detected
#     })

#     # =====================================================
#     # 3️⃣a ANIMAL + NSFW
#     # =====================================================
#     if animal_detected:
#         if nsfw_detected is None:
#             nsfw_detected = is_nsfw(file_path)
#             print("[CHECK] NSFW (animal):", nsfw_detected)

#         if nsfw_detected:
#             print("[STOP] Animal + NSFW")
#             # ✅ STATUS → 3 (Done - early exit)
#             success, status = dynamic_update(
#                 payload=payload,
#                 animal_detected=animal_detected,
#                 weapon_detected=weapon_detected,
#                 nsfw_detected=nsfw_detected,
#                 ai_process_status=3
#             )
#             print("[DB RESULT]", status if success else f"FAILED ({status})")
#             return

#     # =====================================================
#     # 4️⃣ VIOLENCE
#     # =====================================================
#     try:
#         violence_detected = is_violence_detected(file_path)
#         print("[CHECK] Violence:", violence_detected)
#     except Exception as e:
#         print("[ERROR] Violence:", e)

#     # =====================================================
#     # 5️⃣ ALCOHOL DETECTION (YOLO)
#     # =====================================================
#     try:
#         print("[CHECK] Alcohol...")
#         alcohol_detected = is_alcohol_detected(file_path)
#     except Exception as e:
#         print("[ERROR] Alcohol:", e)

#     # =====================================================
#     # 6️⃣ SMOKING DETECTION (YOLO)
#     # =====================================================
#     try:
#         print("[CHECK] Smoking...")
#         smoking_detected = is_smoking_detected(file_path)
#     except Exception as e:
#         print("[ERROR] Smoking:", e)

#     # MAP TO DAS
#     das_detected = alcohol_detected or smoking_detected

#     # =====================================================
#     # FINAL NSFW CHECK
#     # =====================================================
#     if nsfw_detected is None:
#         try:
#             print("[CHECK] Final NSFW check...")
#             nsfw_detected = is_nsfw(file_path)
#         except Exception as e:
#             print("[ERROR] NSFW:", e)

#     # =====================================================
#     # FINAL UPDATE — STATUS → 3 (Fully done)
#     # =====================================================
#     print("[FINAL] Saving results")
#     print("✅ Detection complete.")
#     print(f"   Animal Detected:        {animal_detected}")
#     print(f"   Alcohol Detected:       {alcohol_detected}")
#     print(f"   Smoking Detected:       {smoking_detected}")
#     print(f"   DAS (mapped):           {das_detected}")
#     print(f"   Minor Detected:         {minor_detected}")
#     print(f"   Personal Info Detected: {personal_info_detected}")
#     print(f"   NSFW Detected:          {nsfw_detected}")
#     print(f"   Violence Detected:      {violence_detected}")
#     print(f"   Weapon Detected:        {weapon_detected}")

#     success, status = dynamic_update(
#         payload=payload,
#         animal_detected=animal_detected,
#         das_detected=das_detected,
#         weapon_detected=weapon_detected,
#         minor_detected=minor_detected,
#         personal_info_detected=personal_info_detected,
#         nsfw_detected=nsfw_detected if nsfw_detected else False,
#         violence_detected=violence_detected,
#         ai_process_status=3        # ✅ STATUS → 3 (Fully done)
#     )

#     print("[DB RESULT]", status if success else f"FAILED ({status})")
#     print("[DONE] Moderation completed")


# # =====================================================
# # WORKER LOOP
# # =====================================================
# def worker():
#     print("🚀 Video Moderation Worker started")
#     print("📥 Listening on:", VIDEO_QUEUE)

#     while True:
#         try:
#             item = r.brpop(VIDEO_QUEUE, timeout=REDIS_BRPOP_TIMEOUT)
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

# video_worker.py
import os
import cv2
import redis
import time
import json
from pathlib import Path
from PIL import Image

from model import owl_model, owl_processor, DEVICE
from merged_owlvit_detector import run_merged_detection

from face_detect.minor_detect import is_minor
from meetup_detect.personal_details_detect import detect_personal_info
from violance_detect.violation_detect import is_violence_detected
from alcohol_detect.detect_alcohol import is_alcohol_detected
from smoking_detect.detect_smoking import is_smoking_detected
from nsfw.nsfw_detector import is_nsfw

from dynamic_update import dynamic_update
from config import REDIS_HOST, REDIS_PORT, REDIS_DB, VIDEO_QUEUE, REDIS_BRPOP_TIMEOUT


# =====================================================
# REDIS
# =====================================================
print("[INIT] Connecting to Redis...")
r = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    db=REDIS_DB,
    decode_responses=True
)
print("[INIT] Redis connected")


# =====================================================
# PATH HANDLING
# =====================================================
POSSIBLE_BASE_PATHS = [
    os.getcwd(),
    "/var/www/html/admin.fliqzworld.com/public/storage",
    "/var/www/html/admin.fliqzworld.com/storage",
    "/var/www/html/admin.fliqzworld.com/public_html/storage",
    "D:/codex/bots/NSFW-DETECT-BOT/var/www/html/admin.fliqzworld.com/public/storage",
    "C:/CodeX/fliqz-world-moderation",
    "/Volumes/Niladittya/tools/media/fliqz-world-moderation",
]

def get_valid_base_path():
    for base in POSSIBLE_BASE_PATHS:
        if os.path.exists(base):
            print(f"[PATH] Using base path: {base}")
            return base
    print("[PATH] Using fallback base path")
    return POSSIBLE_BASE_PATHS[0]

SERVER_STORAGE_PATH = get_valid_base_path()

def normalize_file_path(original_file: str) -> str:
    print(f"[PATH] Normalizing file path: {original_file}")
    clean_path = (
        original_file.replace("\\", "/")
        .replace("//", "/")
        .strip()
        .lstrip("/")
    )

    for base in POSSIBLE_BASE_PATHS:
        full_path = os.path.join(base, clean_path).replace("\\", "/")
        if os.path.exists(full_path):
            print(f"[PATH] Resolved path: {full_path}")
            return full_path

    fallback = os.path.join(SERVER_STORAGE_PATH, clean_path).replace("\\", "/")
    print(f"[PATH] Using fallback path: {fallback}")
    return fallback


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


# =====================================================
# MEDIA TYPES
# =====================================================
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv"}


# =====================================================
# STATUS HELPER
# =====================================================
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
# KEYFRAME EXTRACTION
# =====================================================
def extract_candidate_frames(
    video_path: str,
    max_frames: int = 12,
    scene_threshold: float = 25.0
):
    print(f"[VIDEO] Opening video for keyframe extraction: {video_path}")
    cap = cv2.VideoCapture(video_path)

    prev_gray = None
    candidates = []
    frame_idx = 0

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break

        frame_idx += 1
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        if prev_gray is not None:
            diff = cv2.absdiff(gray, prev_gray)
            score = diff.mean()

            if score > scene_threshold:
                print(f"[KEYFRAME] Scene change at frame {frame_idx} (score={score:.2f})")
                candidates.append(frame)

        prev_gray = gray

        if len(candidates) >= max_frames:
            print("[KEYFRAME] Reached max candidate frames")
            break

    cap.release()

    if not candidates:
        print("[KEYFRAME] No scene changes detected, using fallback frame")
        cap = cv2.VideoCapture(video_path)
        ret, frame = cap.read()
        if ret:
            candidates.append(frame)
        cap.release()

    print(f"[KEYFRAME] Selected {len(candidates)} candidate frames")
    return candidates[:max_frames]


# =====================================================
# VIDEO OWL WITH VOTING
# =====================================================
def run_video_with_voting(
    video_path: str,
    min_hits: int = 3,
    min_ratio: float = 0.667
):
    print("[VIDEO] Starting video moderation pipeline")
    frames = extract_candidate_frames(video_path)

    total_frames = len(frames)
    print(f"[VIDEO] Total frames checked: {total_frames}")

    label_hits = {
        "animal": 0,
        "nsfw": 0,
        "weapon": 0
    }

    for idx, frame in enumerate(frames):
        print(f"[OWL] Running OWL on frame {idx + 1}/{total_frames}")

        image = Image.fromarray(
            cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        )

        result = run_merged_detection(
            image,
            owl_model,
            owl_processor,
            DEVICE
        )

        print("[DEBUG] OWL raw result:", result)

        for label in label_hits:
            if result.get(label):
                label_hits[label] += 1
                print(f"[VOTE] {label} hit → {label_hits[label]}")

    label_final = {}

    for label, hits in label_hits.items():
        ratio = hits / total_frames if total_frames > 0 else 0

        label_final[label] = (
            hits >= min_hits or ratio >= min_ratio
        )

        print(
            f"[FINAL] {label.upper()} → "
            f"hits={hits}, ratio={ratio:.2%}, result={label_final[label]}"
        )

    print("[VIDEO] OWL voting completed")
    return label_final


# =====================================================
# PROCESS A SINGLE FILE — returns dict of flags
# =====================================================
def process_single_file(file_path: str) -> dict:
    """
    Run all detections on one file (image or video).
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
        print(f"[SKIP] Unsupported file type: {ext}")
        return flags

    # ── 1. MINOR ──────────────────────────────────────
    try:
        flags["minor_detected"] = is_minor(file_path)
        print("[CHECK] Minor:", flags["minor_detected"])
    except Exception as e:
        print("[ERROR] Minor:", e)

    if flags["minor_detected"]:
        try:
            flags["nsfw_detected"] = is_nsfw(file_path)
            print("[CHECK] NSFW (minor):", flags["nsfw_detected"])
        except Exception as e:
            print("[ERROR] NSFW:", e)

        if flags["nsfw_detected"]:
            print("[STOP] Minor + NSFW → skipping rest of checks for this file")
            return flags

    # ── 2. PERSONAL INFO ──────────────────────────────
    try:
        flags["personal_info_detected"] = detect_personal_info(file_path)
        print("[CHECK] PII:", flags["personal_info_detected"])
    except Exception as e:
        print("[ERROR] PII:", e)

    if flags["personal_info_detected"]:
        print("[STOP] Personal Info → skipping rest of checks for this file")
        return flags

    # ── 3. OWL DETECTION ──────────────────────────────
    if ext in VIDEO_EXT:
        merged = run_video_with_voting(file_path)
    else:
        # For images routed to video worker (mixed array case)
        from image_worker import load_media
        media = load_media(file_path)
        if media is None:
            print("[SKIP] Could not load image media")
            return flags
        merged = run_merged_detection(media, owl_model, owl_processor, DEVICE)

    flags["animal_detected"] = merged["animal"]
    flags["weapon_detected"] = merged["weapon"]

    print("[OWL RESULT]", {
        "animal": flags["animal_detected"],
        "weapon": flags["weapon_detected"]
    })

    if flags["animal_detected"]:
        try:
            flags["nsfw_detected"] = is_nsfw(file_path)
            print("[CHECK] NSFW (animal):", flags["nsfw_detected"])
        except Exception as e:
            print("[ERROR] NSFW:", e)

        if flags["nsfw_detected"]:
            print("[STOP] Animal + NSFW → skipping rest of checks for this file")
            return flags

    # ── 4. VIOLENCE ───────────────────────────────────
    try:
        flags["violence_detected"] = is_violence_detected(file_path)
        print("[CHECK] Violence:", flags["violence_detected"])
    except Exception as e:
        print("[ERROR] Violence:", e)

    # ── 5. ALCOHOL ────────────────────────────────────
    try:
        print("[CHECK] Alcohol...")
        flags["alcohol_detected"] = is_alcohol_detected(file_path)
    except Exception as e:
        print("[ERROR] Alcohol:", e)

    # ── 6. SMOKING ────────────────────────────────────
    try:
        print("[CHECK] Smoking...")
        flags["smoking_detected"] = is_smoking_detected(file_path)
    except Exception as e:
        print("[ERROR] Smoking:", e)

    # ── 7. FINAL NSFW (if not checked yet) ────────────
    if not flags["nsfw_detected"]:
        try:
            print("[CHECK] Final NSFW check...")
            flags["nsfw_detected"] = is_nsfw(file_path)
        except Exception as e:
            print("[ERROR] NSFW:", e)

    return flags


# =====================================================
# PROCESS ONE REDIS MESSAGE (handles single or multi file)
# =====================================================
def process_redis(payload: dict):
    print("\n[WORKER] New moderation task")

    payload["table_name"] = payload.get("table")
    payload["primary_key"] = "id"
    payload["key_value"] = payload.get("id")

    raw_file = payload.get("data", {}).get("file")
    if not raw_file:
        print("[SKIP] No file path")
        return

    # Normalize to list (handles both string and array)
    file_list = normalize_files(raw_file)
    if not file_list:
        print("[SKIP] Empty file list")
        return

    print(f"[WORKER] Total files to process: {len(file_list)}")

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
        print(f"\n[FILE] [{idx + 1}/{len(file_list)}] {file_rel}")

        file_path = normalize_file_path(file_rel)

        if not os.path.exists(file_path):
            print(f"[SKIP] File not found: {file_path}")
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

    print("\n[FINAL] Aggregated results across all files:")
    print(f"   Animal Detected:        {aggregated['animal_detected']}")
    print(f"   Alcohol Detected:       {aggregated['alcohol_detected']}")
    print(f"   Smoking Detected:       {aggregated['smoking_detected']}")
    print(f"   DAS (mapped):           {aggregated['das_detected']}")
    print(f"   Minor Detected:         {aggregated['minor_detected']}")
    print(f"   Personal Info Detected: {aggregated['personal_info_detected']}")
    print(f"   NSFW Detected:          {aggregated['nsfw_detected']}")
    print(f"   Violence Detected:      {aggregated['violence_detected']}")
    print(f"   Weapon Detected:        {aggregated['weapon_detected']}")

    # ✅ STATUS → 3 (Fully done — set ONCE after all files)
    print("[FINAL] Saving results")
    success, status = dynamic_update(
        payload=payload,
        animal_detected=aggregated["animal_detected"],
        das_detected=aggregated["das_detected"],
        weapon_detected=aggregated["weapon_detected"],
        minor_detected=aggregated["minor_detected"],
        personal_info_detected=aggregated["personal_info_detected"],
        nsfw_detected=aggregated["nsfw_detected"] if aggregated["nsfw_detected"] else False,
        violence_detected=aggregated["violence_detected"],
        ai_process_status=3
    )

    print("[DB RESULT]", status if success else f"FAILED ({status})")
    print("[DONE] Moderation completed")


# =====================================================
# WORKER LOOP
# =====================================================
def worker():
    print("🚀 Video Moderation Worker started")
    print("📥 Listening on:", VIDEO_QUEUE)

    while True:
        try:
            item = r.brpop(VIDEO_QUEUE, timeout=REDIS_BRPOP_TIMEOUT)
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