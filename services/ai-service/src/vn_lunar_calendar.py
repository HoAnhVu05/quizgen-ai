# -*- coding: utf-8 -*-
"""
Vietnamese Lunar Calendar (Thuật toán Hồ Ngọc Đức - múi giờ Việt Nam GMT+7).
Dùng để tính chính xác ngày Âm lịch hôm nay, Can Chi, ngày Mùng 1 Tết tiếp theo
và đếm ngược số ngày còn lại tới Tết Nguyên Đán.
"""

from datetime import date, datetime, timedelta, timezone
import math
from typing import Any, Dict, Optional, Tuple
try:
    from zoneinfo import ZoneInfo
except ImportError:
    ZoneInfo = None  # type: ignore

CAN = ["Giáp", "Ất", "Bính", "Đinh", "Mậu", "Kỷ", "Canh", "Tân", "Nhâm", "Quý"]
CHI = ["Tý", "Sửu", "Dần", "Mão", "Thìn", "Tỵ", "Ngọ", "Mùi", "Thân", "Dậu", "Tuất", "Hợi"]
WEEKDAYS_VI = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]


def jd_from_date(dd: int, mm: int, yy: int) -> int:
    a = (14 - mm) // 12
    y = yy + 4800 - a
    m = mm + 12 * a - 3
    jd = dd + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
    if jd < 2299161:
        jd = dd + (153 * m + 2) // 5 + 365 * y + y // 4 - 32083
    return jd


def jd_to_date(jd: int) -> Tuple[int, int, int]:
    if jd > 2299160:
        a = jd + 32044
        b = (4 * a + 3) // 146097
        c = a - (b * 146097) // 4
    else:
        b = 0
        c = jd + 32082
    d = (4 * c + 3) // 1461
    e = c - (1461 * d) // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = b * 100 + d - 4800 + (m // 10)
    return day, month, year


def _new_moon(k: int) -> float:
    T = k / 1236.85
    T2 = T * T
    T3 = T2 * T
    dr = math.pi / 180.0
    jd1 = 2415020.75933 + 29.53058868 * k + 0.0001178 * T2 - 0.000000155 * T3
    jd1 += 0.00033 * math.sin((166.56 + 132.87 * T - 0.009173 * T2) * dr)
    M = 359.2242 + 29.10535608 * k - 0.0000333 * T2 - 0.00000347 * T3
    Mpr = 306.0253 + 385.81691806 * k + 0.0107306 * T2 + 0.00001236 * T3
    F = 21.2964 + 390.67050646 * k - 0.0016528 * T2 - 0.00000239 * T3
    C1 = (0.1734 - 0.000393 * T) * math.sin(M * dr) + 0.0021 * math.sin(2 * dr * M)
    C1 -= 0.4068 * math.sin(Mpr * dr) + 0.0161 * math.sin(dr * 2 * Mpr)
    C1 -= 0.0004 * math.sin(dr * 3 * Mpr)
    C1 += 0.0104 * math.sin(dr * 2 * F) - 0.0051 * math.sin(dr * (M + Mpr))
    C1 -= 0.0074 * math.sin(dr * (M - Mpr)) + 0.0004 * math.sin(dr * (2 * F + M))
    C1 -= 0.0004 * math.sin(dr * (2 * F - M)) - 0.0006 * math.sin(dr * (2 * F + Mpr))
    C1 += 0.0010 * math.sin(dr * (2 * F - Mpr)) + 0.0005 * math.sin(dr * (2 * Mpr + M))
    deltat = (
        -0.000278 + 0.000265 * T + 0.000262 * T2
        if T < -11
        else -0.000152 + 0.000201 * T + 0.000003 * T2
    )
    return jd1 + C1 - deltat


def _sun_longitude(jdn: float) -> float:
    T = (jdn - 2451545.0) / 36525.0
    T2 = T * T
    dr = math.pi / 180.0
    M = 357.52910 + 35999.05030 * T - 0.0001559 * T2 - 0.00000048 * T * T2
    L0 = 280.46645 + 36000.76983 * T + 0.0003032 * T2
    DL = (1.914600 - 0.004817 * T - 0.000014 * T2) * math.sin(dr * M)
    DL += (0.019993 - 0.000101 * T) * math.sin(dr * 2 * M) + 0.000290 * math.sin(dr * 3 * M)
    L = (L0 + DL) * dr
    L = L - math.pi * 2 * int(L / (math.pi * 2))
    return L


def _get_sun_longitude(day_number: int, time_zone: int = 7) -> int:
    return int(_sun_longitude(day_number - 0.5 - time_zone / 24.0) / math.pi * 6)


def _get_new_moon_day(k: int, time_zone: int = 7) -> int:
    return int(_new_moon(k) + 0.5 + time_zone / 24.0)


def _get_lunar_month_11(yy: int, time_zone: int = 7) -> int:
    off = jd_from_date(31, 12, yy) - 2415021
    k = int(off / 29.530588853)
    nm = _get_new_moon_day(k, time_zone)
    sun_long = _get_sun_longitude(nm, time_zone)
    if sun_long >= 9:
        nm = _get_new_moon_day(k - 1, time_zone)
    return nm


def _get_leap_month_offset(a11: int, time_zone: int = 7) -> int:
    k = int((a11 - 2415021.076998695) / 29.530588853 + 0.5)
    last = 0
    i = 1
    arc = _get_sun_longitude(_get_new_moon_day(k + i, time_zone), time_zone)
    while True:
        last = arc
        i += 1
        arc = _get_sun_longitude(_get_new_moon_day(k + i, time_zone), time_zone)
        if not (arc != last and i < 14):
            break
    return i - 1


def solar_to_lunar(dd: int, mm: int, yy: int, time_zone: int = 7) -> Tuple[int, int, int, bool]:
    day_number = jd_from_date(dd, mm, yy)
    k = int((day_number - 2415021.076998695) / 29.530588853)
    month_start = _get_new_moon_day(k + 1, time_zone)
    if month_start > day_number:
        month_start = _get_new_moon_day(k, time_zone)
    a11 = _get_lunar_month_11(yy, time_zone)
    b11 = a11
    if a11 >= month_start:
        lunar_year = yy
        a11 = _get_lunar_month_11(yy - 1, time_zone)
    else:
        lunar_year = yy + 1
        b11 = _get_lunar_month_11(yy + 1, time_zone)
    lunar_day = day_number - month_start + 1
    diff = int((month_start - a11) / 29)
    lunar_leap = False
    lunar_month = diff + 11
    if b11 - a11 > 365:
        leap_month_diff = _get_leap_month_offset(a11, time_zone)
        if diff >= leap_month_diff:
            lunar_month = diff + 10
            if diff == leap_month_diff:
                lunar_leap = True
    if lunar_month > 12:
        lunar_month -= 12
    if lunar_month >= 11 and diff < 4:
        lunar_year -= 1
    return lunar_day, lunar_month, lunar_year, lunar_leap


def lunar_to_solar(lunar_day: int, lunar_month: int, lunar_year: int, lunar_leap: bool = False, time_zone: int = 7) -> Tuple[int, int, int]:
    if lunar_month < 11:
        a11 = _get_lunar_month_11(lunar_year - 1, time_zone)
        b11 = _get_lunar_month_11(lunar_year, time_zone)
    else:
        a11 = _get_lunar_month_11(lunar_year, time_zone)
        b11 = _get_lunar_month_11(lunar_year + 1, time_zone)
    k = int(0.5 + (a11 - 2415021.076998695) / 29.530588853)
    off = lunar_month - 11
    if off < 0:
        off += 12
    if b11 - a11 > 365:
        leap_off = _get_leap_month_offset(a11, time_zone)
        leap_month = leap_off - 2
        if leap_month < 0:
            leap_month += 12
        if lunar_leap and lunar_month != leap_month:
            return 0, 0, 0
        elif lunar_leap or off >= leap_off:
            off += 1
    month_start = _get_new_moon_day(k + off, time_zone)
    return jd_to_date(month_start + lunar_day - 1)


def get_year_can_chi(lunar_year: int) -> str:
    return f"{CAN[(lunar_year + 6) % 10]} {CHI[(lunar_year + 8) % 12]}"


def get_vietnam_calendar_summary(now_dt: datetime) -> Dict[str, object]:
    """Trả về thông tin Lịch Dương, Lịch Âm và đếm ngược Tết Nguyên Đán chính xác theo GMT+7."""
    today = now_dt.date()
    ld, lm, ly, is_leap = solar_to_lunar(today.day, today.month, today.year, 7)
    leap_txt = " (nhuận)" if is_leap else ""
    year_cc = get_year_can_chi(ly)

    # Tìm Mùng 1 Tết sắp tới gần nhất
    tet_solar = None
    tet_lunar_year = ly
    for cand_ly in (ly, ly + 1):
        td, tm, ty = lunar_to_solar(1, 1, cand_ly, False, 7)
        if td > 0:
            cand_date = date(ty, tm, td)
            if cand_date >= today:
                tet_solar = cand_date
                tet_lunar_year = cand_ly
                break

    days_to_tet = (tet_solar - today).days if tet_solar else 0
    tet_cc = get_year_can_chi(tet_lunar_year)
    tet_str = tet_solar.strftime("%d/%m/%Y") if tet_solar else "N/A"
    return {
        "lunarDay": ld,
        "lunarMonth": lm,
        "lunarYear": ly,
        "lunarYearCanChi": year_cc,
        "lunarText": f"ngày {ld:02d} tháng {lm:02d}{leap_txt} năm {year_cc} ({ly})",
        "nextTetYearCanChi": tet_cc,
        "nextTetSolar": tet_str,
        "daysToNextTet": days_to_tet,
    }


def get_vietnam_now() -> datetime:
    """Trả về datetime hiện tại theo múi giờ Việt Nam GMT+7."""
    if ZoneInfo is not None:
        try:
            return datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
        except Exception:
            pass
    return datetime.now(timezone(timedelta(hours=7)))


def format_vietnam_time_context(now_dt: Optional[datetime] = None) -> Dict[str, Any]:
    """Định dạng ngữ cảnh ngày dương, âm lịch và Tết Nguyên Đán GMT+7 để tiêm vào mọi prompt LLM."""
    dt = now_dt or get_vietnam_now()
    cal = get_vietnam_calendar_summary(dt)
    weekday_vi = WEEKDAYS_VI[dt.weekday()]
    solar_date = dt.strftime("%d/%m/%Y")
    cur_time = dt.strftime("%H:%M")
    prompt_line = (
        f"THỜI GIAN THỰC (GMT+7): {weekday_vi}, ngày {solar_date}, {cur_time} | "
        f"Âm lịch: {cal['lunarText']} | Tết {cal['nextTetYearCanChi']}: {cal['nextTetSolar']} (còn {cal['daysToNextTet']} ngày)"
    )
    return {
        **cal,
        "timezone": "Asia/Ho_Chi_Minh (GMT+7)",
        "solarDate": solar_date,
        "weekdayVi": weekday_vi,
        "currentTime": cur_time,
        "currentYear": dt.year,
        "promptLine": prompt_line,
    }
