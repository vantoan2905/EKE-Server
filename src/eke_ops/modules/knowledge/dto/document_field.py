from eke_ops.modules.ocr.dto.ocr_extracted_field import OCRExtractedField


class DocumentField(OCRExtractedField):
    reviewed_value: str | None = None
