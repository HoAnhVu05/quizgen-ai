import asyncio
import base64
import ipaddress
import os
import socket
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse


class MoodleBridgeError(Exception):
    def __init__(self, message: str, status_code: int = 400, error_code: str = "moodle_error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


_MOODLE_ERROR_MAP = {
    "invalidtoken": ("Token Web Service Moodle không hợp lệ hoặc đã hết hạn.", 401),
    "accessexception": ("Tài khoản Moodle không có quyền thêm câu hỏi vào khóa học này (moodle/question:add).", 403),
    "servicenotavailable": ("Web Service chưa được bật trên hệ thống Moodle đích.", 503),
    "missingparam": ("Thiếu tham số bắt buộc khi gọi Moodle Web Service.", 400),
    "invalidrecord": ("Không tìm thấy khóa học hoặc danh mục câu hỏi trên Moodle.", 404),
}


def _is_production_env() -> bool:
    return os.getenv("ENVIRONMENT", "").strip().lower() == "production"


def validate_moodle_url(raw_url: str) -> str:
    """Chuẩn hóa và kiểm tra an toàn URL Moodle (chống SSRF; chặn IP nội bộ/localhost/Docker trong production)."""
    cleaned = str(raw_url or "").strip().rstrip("/")
    if not cleaned:
        raise MoodleBridgeError("Vui lòng nhập đường dẫn Moodle URL (ví dụ: https://courses.ut.edu.vn hoặc http://localhost:8088).", 400)

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise MoodleBridgeError("Moodle URL chỉ hỗ trợ giao thức http:// hoặc https://.", 400)
    if not parsed.netloc or not parsed.hostname:
        raise MoodleBridgeError("Moodle URL không hợp lệ.", 400)
    if parsed.username or parsed.password:
        raise MoodleBridgeError("Không được chứa thông tin đăng nhập trực tiếp trong Moodle URL.", 400)

    host = parsed.hostname.strip().lower()
    is_prod = _is_production_env()
    try:
        ip_obj = ipaddress.ip_address(host)
        if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
            ip_obj = ip_obj.ipv4_mapped
        if ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_unspecified:
            raise MoodleBridgeError("Địa chỉ IP đích không được phép truy cập.", 400)
        if is_prod and (ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_reserved):
            raise MoodleBridgeError("Không được phép kết nối tới địa chỉ IP nội bộ hoặc loopback trong môi trường Production.", 400)
    except ValueError:
        if host in ("metadata.google.internal", "metadata"):
            raise MoodleBridgeError("Tên miền đích không được phép truy cập.", 400)
        if is_prod and (
            host == "localhost"
            or host.endswith(".localhost")
            or host.endswith(".local")
            or host.endswith(".internal")
            or "." not in host
        ):
            raise MoodleBridgeError("Không được phép kết nối tới localhost hoặc tên container nội bộ trong môi trường Production.", 400)

    base_path = parsed.path.rstrip("/")
    return f"{parsed.scheme}://{parsed.netloc}{base_path}"


async def validate_moodle_url_runtime(raw_url: str) -> str:
    """Xác thực URL Moodle kèm phân giải DNS bất đồng bộ chống DNS-rebinding SSRF trong Production."""
    safe_url = validate_moodle_url(raw_url)
    if _is_production_env():
        host = (urlparse(safe_url).hostname or "").strip().lower()
        try:
            infos = await asyncio.to_thread(socket.getaddrinfo, host, None)
        except socket.gaierror:
            raise MoodleBridgeError(f"Không thể phân giải tên miền Moodle ({host}).", 400)
        if not infos:
            raise MoodleBridgeError(f"Không thể phân giải tên miền Moodle ({host}).", 400)
        for info in infos:
            ip_str = str(info[4][0]).split("%")[0]
            ip_obj = ipaddress.ip_address(ip_str)
            if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
                ip_obj = ip_obj.ipv4_mapped
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_reserved
                or ip_obj.is_multicast
                or ip_obj.is_unspecified
            ):
                raise MoodleBridgeError(
                    "Tên miền Moodle phân giải về địa chỉ IP nội bộ hoặc không được phép trong môi trường Production.",
                    400,
                )
    return safe_url


def _rewrite_local_docker_url(normalized_url: str) -> tuple[str, Optional[str]]:
    """
    Khi exam-service chạy trong Docker, `localhost:8088` từ trình duyệt cần ánh xạ sang
    `MOODLE_INTERNAL_URL` hoặc `http://quizgen-moodle-app:8080` kèm header `Host` gốc.
    """
    parsed = urlparse(normalized_url)
    host = (parsed.hostname or "").lower()
    in_docker = os.path.exists("/.dockerenv")
    if in_docker and host in ("localhost", "127.0.0.1"):
        internal_override = os.getenv("MOODLE_INTERNAL_URL", "").strip().rstrip("/")
        if internal_override:
            return internal_override, parsed.netloc
        base_path = parsed.path.rstrip("/")
        return f"http://quizgen-moodle-app:8080{base_path}", parsed.netloc
    return normalized_url, None


def _raise_if_moodle_exception(payload: Any) -> None:
    if isinstance(payload, dict) and payload.get("exception"):
        err_code = str(payload.get("errorcode") or "moodle_exception")
        mapped = _MOODLE_ERROR_MAP.get(err_code)
        if mapped:
            raise MoodleBridgeError(mapped[0], status_code=mapped[1], error_code=err_code)
        detail = str(payload.get("message") or payload.get("debuginfo") or err_code)
        raise MoodleBridgeError(f"Moodle phản hồi lỗi ({err_code}): {detail}", status_code=400, error_code=err_code)


class MoodleClient:
    """Client bất đồng bộ giao tiếp với plugin local_quizgen_bridge trên Moodle."""

    @staticmethod
    async def exchange_credentials_for_token(
        moodle_url: str,
        username: str,
        password: str,
        service: str = "quizgen_bridge",
    ) -> Dict[str, str]:
        """Đổi tài khoản Moodle/Courses lấy WS token qua /login/token.php (chặn SSRF/3xx, không log mật khẩu)."""
        clean_user = str(username or "").strip()
        if not clean_user or not password:
            raise MoodleBridgeError("Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu Moodle.", 400)
        safe_url = await validate_moodle_url_runtime(moodle_url)
        target_base, host_header = _rewrite_local_docker_url(safe_url)
        endpoint = f"{target_base}/login/token.php"
        req_headers = {
            "User-Agent": "QuizGenAI-Bridge/1.0",
            "Accept": "application/json",
            **({"Host": host_header} if host_header else {}),
        }
        svc = str(service or "quizgen_bridge").strip() or "quizgen_bridge"
        candidates: List[str] = [clean_user]
        if "@" in clean_user:
            local_part = clean_user.split("@", 1)[0].strip()
            if local_part and local_part != clean_user:
                candidates.append(local_part)

        data: Any = None
        matched_user = clean_user
        try:
            import httpx

            async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as client:
                for cand in candidates:
                    resp = await client.post(
                        endpoint,
                        headers=req_headers,
                        data={"username": cand, "password": password, "service": svc},
                    )
                    if 300 <= resp.status_code < 400:
                        raise MoodleBridgeError(
                            "Máy chủ Moodle yêu cầu chuyển hướng (HTTP 3xx). Vui lòng nhập đúng URL đích cuối cùng (HTTPS).",
                            400,
                        )
                    if resp.status_code >= 400:
                        raise MoodleBridgeError(f"Máy chủ Moodle trả về HTTP {resp.status_code}.", 502)
                    try:
                        data = resp.json()
                    except Exception:
                        raise MoodleBridgeError("Phản hồi từ Moodle không phải JSON hợp lệ.", 502)
                    token = str(data.get("token") or "").strip() if isinstance(data, dict) else ""
                    if token:
                        matched_user = cand
                        return {"moodleUrl": safe_url, "wsToken": token, "username": matched_user}
        except httpx.TimeoutException:
            raise MoodleBridgeError("Kết nối tới máy chủ Moodle bị quá thời gian (timeout).", 504)
        except httpx.RequestError as exc:
            raise MoodleBridgeError(f"Không thể kết nối tới Moodle ({type(exc).__name__}).", 502)

        err_msg = str(data.get("error") or "Tên đăng nhập hoặc mật khẩu Moodle không chính xác.") if isinstance(data, dict) else "Xác thực Moodle thất bại."
        raise MoodleBridgeError(err_msg, 401, error_code="invalid_credentials")

    @staticmethod
    async def fetch_courses(moodle_url: str, ws_token: str) -> Dict[str, Any]:
        token = str(ws_token or "").strip()
        if not token:
            raise MoodleBridgeError("Vui lòng nhập Web Service Token của Moodle.", 400)

        safe_url = await validate_moodle_url_runtime(moodle_url)
        target_base, host_header = _rewrite_local_docker_url(safe_url)
        endpoint = f"{target_base}/webservice/rest/server.php"
        req_headers = {
            "User-Agent": "QuizGenAI-Bridge/1.0",
            "Accept": "application/json",
            **({"Host": host_header} if host_header else {}),
        }

        try:
            import httpx

            async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as client:
                resp = await client.post(
                    endpoint,
                    headers=req_headers,
                    data={
                        "wstoken": token,
                        "wsfunction": "local_quizgen_bridge_get_courses",
                        "moodlewsrestformat": "json",
                    },
                )
        except httpx.TimeoutException:
            raise MoodleBridgeError("Kết nối tới máy chủ Moodle bị quá thời gian (timeout).", 504)
        except httpx.RequestError as exc:
            raise MoodleBridgeError(f"Không thể kết nối tới Moodle ({exc}).", 502)

        if 300 <= resp.status_code < 400:
            raise MoodleBridgeError(
                "Máy chủ Moodle yêu cầu chuyển hướng (HTTP 3xx). Vui lòng nhập đúng URL đích cuối cùng (HTTPS).",
                400,
            )

        if resp.status_code >= 400:
            raise MoodleBridgeError(f"Máy chủ Moodle trả về HTTP {resp.status_code}.", 502)

        try:
            data = resp.json()
        except Exception:
            raise MoodleBridgeError("Phản hồi từ Moodle không phải JSON hợp lệ (kiểm tra lại URL hoặc bật REST protocol).", 502)

        _raise_if_moodle_exception(data)
        courses: List[Dict[str, Any]] = data if isinstance(data, list) else []
        return {"moodleUrl": safe_url, "courses": courses}

    @staticmethod
    async def push_moodle_xml(
        moodle_url: str,
        ws_token: str,
        course_id: int,
        xml_content: str,
        category_id: Optional[int] = 0,
    ) -> Dict[str, Any]:
        token = str(ws_token or "").strip()
        if not token:
            raise MoodleBridgeError("Vui lòng nhập Web Service Token của Moodle.", 400)
        if not course_id or int(course_id) <= 0:
            raise MoodleBridgeError("Vui lòng chọn khóa học đích trên Moodle.", 400)
        if not str(xml_content or "").strip():
            raise MoodleBridgeError("Nội dung Moodle XML trống.", 400)

        safe_url = await validate_moodle_url_runtime(moodle_url)
        target_base, host_header = _rewrite_local_docker_url(safe_url)
        endpoint = f"{target_base}/webservice/rest/server.php"
        req_headers = {
            "User-Agent": "QuizGenAI-Bridge/1.0",
            "Accept": "application/json",
            **({"Host": host_header} if host_header else {}),
        }

        xml_b64 = base64.b64encode(str(xml_content).encode("utf-8")).decode("ascii")

        try:
            import httpx

            async with httpx.AsyncClient(timeout=30.0, follow_redirects=False) as client:
                resp = await client.post(
                    endpoint,
                    headers=req_headers,
                    data={
                        "wstoken": token,
                        "wsfunction": "local_quizgen_bridge_import_xml",
                        "moodlewsrestformat": "json",
                        "courseid": str(int(course_id)),
                        "categoryid": str(int(category_id or 0)),
                        "xml_base64": xml_b64,
                    },
                )
        except httpx.TimeoutException:
            raise MoodleBridgeError("Đẩy đề sang Moodle bị quá thời gian (timeout).", 504)
        except httpx.RequestError as exc:
            raise MoodleBridgeError(f"Không thể kết nối tới Moodle ({exc}).", 502)

        if 300 <= resp.status_code < 400:
            raise MoodleBridgeError(
                "Máy chủ Moodle yêu cầu chuyển hướng (HTTP 3xx). Vui lòng nhập đúng URL đích cuối cùng (HTTPS).",
                400,
            )

        if resp.status_code >= 400:
            raise MoodleBridgeError(f"Máy chủ Moodle trả về HTTP {resp.status_code}.", 502)

        try:
            data = resp.json()
        except Exception:
            raise MoodleBridgeError("Phản hồi từ Moodle không phải JSON hợp lệ.", 502)

        _raise_if_moodle_exception(data)
        if not isinstance(data, dict) or not data.get("success"):
            raise MoodleBridgeError("Moodle không xác nhận nạp câu hỏi thành công.", 502)

        raw_qids = str(data.get("question_ids") or "")
        qids = [int(x) for x in raw_qids.split(",") if x.strip().isdigit()]
        return {
            "success": True,
            "moodleUrl": safe_url,
            "courseId": int(data.get("course_id") or course_id),
            "categoryId": int(data.get("category_id") or category_id or 0),
            "importedCount": int(data.get("imported_count") or len(qids)),
            "questionIds": qids,
            "message": str(data.get("message") or "Đã đẩy đề thành công sang Moodle Question Bank."),
        }
