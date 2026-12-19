from contextlib import contextmanager

from fastapi import HTTPException

from eke_ops.modules.identity.policy import AuthorizationDenied
from eke_ops.modules.knowledge.service.document_conflict import DocumentConflict
from eke_ops.modules.knowledge.service.document_not_found import DocumentNotFound
from eke_ops.modules.ocr.service import ImageTooLarge, UnsupportedImage


@contextmanager
def document_http_errors():
    try:
        yield
    except DocumentNotFound as exc:
        raise HTTPException(404, "Document or version not found") from exc
    except AuthorizationDenied as exc:
        raise HTTPException(403, "Document operation denied") from exc
    except DocumentConflict as exc:
        raise HTTPException(409, "Document state changed; reload and retry") from exc
    except ImageTooLarge as exc:
        raise HTTPException(413, "File exceeds 25 MB") from exc
    except UnsupportedImage as exc:
        raise HTTPException(415, "Unsupported document type") from exc
    except ValueError as exc:
        raise HTTPException(422, "Invalid document request") from exc
