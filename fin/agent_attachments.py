"""Opt-in PDF attachment route for an authenticated agent API, not the web app."""

import binascii
import json
from base64 import b64decode
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from fin import details

MAX_PDF_BYTES = 512 * 1024
MAX_ENCODED = 4 * ((MAX_PDF_BYTES + 2) // 3)
MAX_JSON_BYTES = MAX_ENCODED + 128


def router(require_write: Callable[..., Any]) -> APIRouter:
    """Mount only on the private agent API, with its existing write authorization."""
    routes = APIRouter(dependencies=[Depends(require_write)])

    @routes.post("/transactions/{entry_id}/attachment")
    async def attach_pdf(entry_id: str, request: Request):
        if request.headers.get("content-type", "").split(";", 1)[0].strip() != "application/json":
            raise HTTPException(415, "expected application/json")
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > MAX_JSON_BYTES:
                raise HTTPException(413, "attachment too large")
            body.extend(part)

        try:
            payload = json.loads(body)
        except (ValueError, RecursionError):
            raise HTTPException(400, "invalid JSON") from None
        if not isinstance(payload, dict) or set(payload) != {"pdf_base64"}:
            raise HTTPException(400, "expected only pdf_base64")
        encoded = payload["pdf_base64"]
        if not isinstance(encoded, str) or not encoded:
            raise HTTPException(400, "expected non-empty base64")
        if len(encoded) > MAX_ENCODED:
            raise HTTPException(413, "attachment too large")
        try:
            pdf = b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise HTTPException(400, "invalid base64") from None
        if len(pdf) > MAX_PDF_BYTES:
            raise HTTPException(413, "attachment too large")
        if not pdf.startswith(b"%PDF-"):
            raise HTTPException(415, "expected a PDF")

        try:
            detail = await run_in_threadpool(details.attach, entry_id, "receipt.pdf", pdf)
        except KeyError:
            raise HTTPException(404, "transaction not found") from None
        return {"id": detail["id"], "documents": detail["documents"]}

    return routes
