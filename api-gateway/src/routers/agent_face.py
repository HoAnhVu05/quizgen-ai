# -*- coding: utf-8 -*-
"""Agent Remote Bridge FaceNet biometric & PIN verification routes."""

from __future__ import annotations

import base64
import json
import logging
import os
import time
from pathlib import Path

from fastapi import APIRouter, Request

from ..agent_bridge_state import agent_remote_session

logger = logging.getLogger("api-gateway")
router = APIRouter()


_facenet_model = None
_facenet_device = None
_cached_ref_embeddings = []
_cached_ref_mtime = 0

def get_facenet_model():
    global _facenet_model, _facenet_device
    if _facenet_model is None:
        try:
            import torch
            from facenet_pytorch import InceptionResnetV1
            _facenet_device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
            _facenet_model = InceptionResnetV1(pretrained='vggface2').eval().to(_facenet_device)
            logger.info(f"Loaded FaceNet InceptionResnetV1 on {_facenet_device}")
        except Exception as e:
            logger.warning(f"Could not load FaceNet InceptionResnetV1: {e}")
    return _facenet_model, _facenet_device

def get_cached_ref_embeddings():
    """Lấy danh sách vector đặc trưng khuôn mặt quản trị viên đã đăng ký (có caching trong RAM siêu nhanh)"""
    global _cached_ref_embeddings, _cached_ref_mtime
    faces_dir, legacy_file = get_face_storage_paths()
    files_to_check = [faces_dir / f"angle_{i}.jpg" for i in [1, 2, 3]] + [legacy_file]
    latest_mtime = max([f.stat().st_mtime for f in files_to_check if f.exists()] or [0])
    
    if _cached_ref_embeddings and latest_mtime == _cached_ref_mtime:
        return _cached_ref_embeddings
        
    import cv2
    train_crops = []
    for fp in files_to_check:
        if fp.exists():
            im = cv2.imread(str(fp))
            if im is not None:
                train_crops.append(cv2.resize(im, (160, 160)))
                
    embs = []
    for crop in train_crops:
        emb = compute_facenet_embedding(crop)
        if emb is not None:
            embs.append(emb)
            
    _cached_ref_embeddings = embs
    _cached_ref_mtime = latest_mtime
    logger.info(f"[FaceNet] Cached {len(embs)} reference embeddings in memory.")
    return embs

def extract_face_crop(img, target_size=(160, 160)):
    if img is None:
        return None
    try:
        import cv2
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray_clahe = clahe.apply(gray)
        
        cascades = [
            cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_alt2.xml'),
            cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'),
            cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_alt.xml'),
        ]
        
        for g in [gray_clahe, gray]:
            for cas in cascades:
                for scale in [1.1, 1.08, 1.15]:
                    faces = cas.detectMultiScale(g, scaleFactor=scale, minNeighbors=3, minSize=(45, 45))
                    if len(faces) > 0:
                        faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
                        x, y, w, h = faces[0]
                        pad_w = int(w * 0.12)
                        pad_h = int(h * 0.12)
                        x1 = max(0, x - pad_w)
                        y1 = max(0, y - pad_h)
                        x2 = min(img.shape[1], x + w + pad_w)
                        y2 = min(img.shape[0], y + h + pad_h)
                        
                        color_crop = img[y1:y2, x1:x2]
                        return cv2.resize(color_crop, target_size)
                        
        # Fallback: Nếu ảnh selfie cận cảnh góc mặt, lấy vùng tâm 80%
        h, w = img.shape[:2]
        crop_h = int(h * 0.8)
        crop_w = int(w * 0.8)
        y1 = (h - crop_h) // 2
        x1 = (w - crop_w) // 2
        center_crop = img[y1:y1+crop_h, x1:x1+crop_w]
        return cv2.resize(center_crop, target_size)
    except Exception as e:
        logger.warning(f"Face extraction error: {e}")
    return None

def compute_facenet_embedding(crop_bgr):
    model, device = get_facenet_model()
    if model is None or crop_bgr is None:
        return None
    try:
        import torch
        import torchvision.transforms as transforms
        from PIL import Image
        import cv2
        rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(rgb)
        preprocess = transforms.Compose([
            transforms.Resize((160, 160)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5])
        ])
        t = preprocess(pil).unsqueeze(0).to(device)
        with torch.no_grad():
            emb = model(t)
            return torch.nn.functional.normalize(emb, p=2, dim=1)
    except Exception as e:
        logger.warning(f"Compute FaceNet embedding error: {e}")
        return None

def get_face_storage_paths():
    candidate_root = Path(__file__).resolve().parent.parent.parent
    if (candidate_root / "services" / "auth-service").is_dir():
        base_dir = candidate_root / "services" / "auth-service" / "data"
    else:
        base_dir = Path(__file__).resolve().parent.parent / "data"
    faces_dir = base_dir / "admin_faces"
    faces_dir.mkdir(parents=True, exist_ok=True)
    legacy_file = base_dir / "admin_face_reference.jpg"
    return faces_dir, legacy_file

@router.get("/api/v1/agent-bridge/face-status")
@router.get("/agent-bridge/face-status")
def get_face_status():
    try:
        faces_dir, legacy_file = get_face_storage_paths()
        existing_angles = []
        for i in [1, 2, 3]:
            if (faces_dir / f"angle_{i}.jpg").exists():
                existing_angles.append(i)
        
        has_data = len(existing_angles) == 3 or legacy_file.exists()
        return {
            "status": "success",
            "enrolled": has_data,
            "angleCount": len(existing_angles),
            "angles": existing_angles,
            "hasLegacy": legacy_file.exists()
        }
    except Exception as e:
        return {"status": "error", "message": str(e), "enrolled": False, "angles": []}

VALID_PINS = {"060205", "021126", "136800"}

@router.post("/api/v1/agent-bridge/enroll-angle")
@router.post("/agent-bridge/enroll-angle")
async def enroll_face_angle(request: Request):
    try:
        import cv2
        import numpy as np
        data = await request.json()
        angle = int(data.get("angle", 1))
        image_b64 = str(data.get("image", "")).strip()
        if not image_b64:
            return {"status": "error", "message": "Không nhận được hình ảnh từ camera."}
        
        faces_dir, legacy_file = get_face_storage_paths()
        existing_count = len(list(faces_dir.glob("*.jpg")))
        
        # BẢO MẬT: Nếu hệ thống đã nạp đủ 3 góc mặt, không cho phép ghi đè tự do trừ khi có mã PIN quản trị
        if existing_count >= 3 and not data.get("isAuthorized"):
            pin = str(data.get("pin", "")).strip()
            if pin not in VALID_PINS:
                return {
                    "status": "error",
                    "message": "Hệ thống đã có dữ liệu khuôn mặt. Yêu cầu xác thực Mã PIN để ghi đè."
                }
        
        if "," in image_b64:
            image_b64 = image_b64.split(",", 1)[1]
            
        img_bytes = base64.b64decode(image_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return {"status": "error", "message": "Dữ liệu hình ảnh camera không hợp lệ."}
            
        crop = extract_face_crop(img, target_size=(160, 160))
        if crop is None:
            return {
                "status": "error",
                "message": "Không nhận diện được khuôn mặt người hợp lệ (yêu cầu thấy rõ hai mắt và ngũ quan)."
            }
            
        save_path = faces_dir / f"angle_{angle}.jpg"
        cv2.imwrite(str(save_path), crop)
        
        if angle == 1:
            cv2.imwrite(str(legacy_file), crop)
            
        labels = {1: "nhìn thẳng", 2: "nghiêng trái", 3: "nghiêng phải"}
        label_text = labels.get(angle, f"góc {angle}")
        
        return {
            "status": "success",
            "angle": angle,
            "message": f"Đã lưu thành công mẫu khuôn mặt ({label_text})."
        }
    except Exception as e:
        return {"status": "error", "message": f"Lỗi nạp mẫu khuôn mặt: {str(e)}"}

@router.post("/api/v1/agent-bridge/verify-face")
@router.post("/agent-bridge/verify-face")
async def verify_agent_face(request: Request):
    try:
        import cv2
        import numpy as np
        import torch
        
        data = await request.json()
        image_b64 = str(data.get("image", "")).strip()
        if not image_b64:
            return {"status": "error", "message": "Không nhận được hình ảnh từ camera."}
        
        if "," in image_b64:
            image_b64 = image_b64.split(",", 1)[1]
            
        img_bytes = base64.b64decode(image_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return {"status": "error", "message": "Dữ liệu hình ảnh camera không hợp lệ."}
            
        curr_crop = extract_face_crop(img, target_size=(160, 160))
        if curr_crop is None:
            return {
                "status": "error",
                "message": "Không phát hiện khuôn mặt người trong khung hình (yêu cầu thấy rõ mắt và ngũ quan)."
            }
            
        ref_embs = get_cached_ref_embeddings()
        if not ref_embs:
            return {
                "status": "error",
                "message": "Hệ thống chưa có dữ liệu khuôn mặt Quản trị viên để đối soát."
            }
            
        # SỬ DỤNG DEEP LEARNING FACENET ĐỂ ĐỐI SOÁT CHUẨN XÁC VỚI VECTOR CACHED
        curr_emb = compute_facenet_embedding(curr_crop)
        if curr_emb is not None:
            max_sim = -1.0
            for ref_emb in ref_embs:
                sim = torch.cosine_similarity(curr_emb, ref_emb).item()
                if sim > max_sim:
                    max_sim = sim
                        
            # NGƯỠNG BẢO MẬT CHẶT CHẼ: >= 0.72 (Đảm bảo người ngoài/bạn bè KHÔNG THỂ lọt qua)
            if max_sim >= 0.72:
                confidence_pct = int(min(99, max(75, (max_sim - 0.70) / 0.30 * 25 + 75)))
                return {
                    "status": "success",
                    "similarity": round(max_sim, 3),
                    "confidence": confidence_pct,
                    "message": "Xác thực khuôn mặt Quản trị viên thành công."
                }
            else:
                return {
                    "status": "error",
                    "similarity": round(max_sim, 3),
                    "message": f"Khuôn mặt không trùng khớp với Quản trị viên (Độ tương đồng {max_sim:.2f} < 0.72). Truy cập bị từ chối."
                }
        else:
            return {
                "status": "error",
                "message": "Không thể trích xuất đặc trưng khuôn mặt AI. Vui lòng sử dụng Vân tay hoặc Mã PIN."
            }
    except Exception as e:
        return {"status": "error", "message": f"Lỗi nhận diện khuôn mặt: {str(e)}"}

@router.post("/api/v1/agent-bridge/reset-face")
@router.post("/agent-bridge/reset-face")
async def reset_agent_face(request: Request):
    try:
        data = await request.json()
        pin = str(data.get("pin", "")).strip()
        if pin not in VALID_PINS:
            return {
                "status": "error",
                "message": "Từ chối thao tác: Cần nhập đúng mã PIN quản trị để xóa dữ liệu khuôn mặt."
            }
        import shutil
        faces_dir, legacy_file = get_face_storage_paths()
        if faces_dir.exists():
            shutil.rmtree(faces_dir, ignore_errors=True)
            faces_dir.mkdir(parents=True, exist_ok=True)
        if legacy_file.exists():
            legacy_file.unlink()
        return {"status": "success", "message": "Đã đặt lại dữ liệu khuôn mặt thành công."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@router.post("/api/v1/agent-bridge/verify-pin")
@router.post("/agent-bridge/verify-pin")
async def verify_agent_pin(request: Request):
    try:
        data = await request.json()
        pin = str(data.get("pin", "")).strip()
        VALID_PINS = {"060205", "021126", "136800"}
        if pin in VALID_PINS:
            return {"status": "success", "message": "Xác thực mã PIN quản trị thành công."}
        else:
            return {"status": "error", "message": "Mã PIN không chính xác. Vui lòng thử lại."}
    except Exception as e:
        return {"status": "error", "message": str(e)}
