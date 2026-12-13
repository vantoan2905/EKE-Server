"""Engines that turn an uploaded document into Markdown.

Only a mock engine exists for now, so the UI can be built against the final
response shape. A real engine implements ``MarkdownEngine`` and is selected
with the ``OCR_MARKDOWN_ENGINE`` setting; the HTTP contract stays the same.
"""
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

PDF = "application/pdf"
MAX_MOCK_PAGES = 5
_PDF_PAGE = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")


@dataclass(frozen=True)
class MarkdownResult:
    markdown: str
    pages: int
    engine: str
    is_mock: bool


class MarkdownEngine(Protocol):
    def convert(self, path: Path, media_type: str) -> MarkdownResult:
        """Convert one local PDF or image file to Markdown."""
        ...


class MockMarkdownEngine:
    """Returns sample Markdown in the shape real OCR output will have. The file content is not read
    except to count PDF pages."""

    name = "mock"

    def convert(self, path: Path, media_type: str) -> MarkdownResult:
        pages = count_pdf_pages(path) if media_type == PDF else 1
        shown = min(pages, MAX_MOCK_PAGES)
        parts = [_NOTICE, _PAGE_ONE]
        parts += [_other_page(number) for number in range(2, shown + 1)]
        if pages > shown:
            parts.append(f"<!-- {pages - shown} more page(s) omitted in the mock result -->\n")
        return MarkdownResult("\n".join(parts), pages, self.name, True)


def count_pdf_pages(path: Path) -> int:
    """Rough page count from PDF page objects; at least 1. Good enough for a mock."""
    return max(1, len(_PDF_PAGE.findall(path.read_bytes())))


_NOTICE = """\
> **Mock OCR result.** OCR is not connected yet; this sample shows the format the real result will use.
"""

_PAGE_ONE = """\
<!-- page 1 -->

# HÓA ĐƠN BÁN HÀNG

**Số hóa đơn:** 2026-1213  
**Ngày:** 13/12/2026  
**Khách hàng:** Nguyễn Văn An  
**Địa chỉ:** 12 Lê Lợi, Quận 1, TP. Hồ Chí Minh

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


def _other_page(number: int) -> str:
    return f"""\
<!-- page {number} -->

## Trang {number}

Đoạn văn bản mẫu của trang {number}. Kết quả OCR thật sẽ giữ thứ tự đọc, tiêu đề, danh sách và bảng của trang.
"""
