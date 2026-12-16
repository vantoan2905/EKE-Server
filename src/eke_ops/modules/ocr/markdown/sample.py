import re
from pathlib import Path

PDF = "application/pdf"
MAX_MOCK_PAGES = 5
_PDF_PAGE = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")


def count_pdf_pages(path: Path) -> int:
    """Rough page count from PDF page objects; at least 1. Good enough for a mock."""
    return max(1, len(_PDF_PAGE.findall(path.read_bytes())))


NOTICE = """\
> **Mock OCR result.** OCR is not connected yet; this sample shows the format the real result will use.
"""


PAGE_ONE = """\
<!-- page 1 -->

# HÓA ĐƠN BÁN HÀNG

**Số hóa đơn:** 2026-1213

**Ngày:** 13/12/2026

**Khách hàng:** Khách hàng mẫu

## Chi tiết hàng hóa

| STT | Mô tả | Số lượng | Đơn giá (VND) | Thành tiền (VND) |
| ---: | --- | ---: | ---: | ---: |
| 1 | Giấy in A4 | 10 | 75.000 | 750.000 |
| 2 | Mực máy in | 2 | 250.000 | 500.000 |

**Tổng cộng:** 1.250.000 VND

## Ghi chú

- Thanh toán trong vòng 30 ngày.
- Hàng đã giao đủ và đúng chủng loại.
"""


def other_page(number: int) -> str:
    return f"""\
<!-- page {number} -->

## Trang {number}

Đoạn văn bản mẫu của trang {number}. Kết quả OCR thật sẽ giữ thứ tự đọc, tiêu đề, danh sách và bảng của trang.
"""
