from base64 import b64encode

from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from fin import agent_attachments, details

PDF = b"%PDF-1.4\nsynthetic attachment\n%%EOF"


def encode(data):
    return b64encode(data).decode("ascii")


def auth(authorization: str = Header(default="")):
    if authorization != "Bearer synthetic-test-writer":
        raise HTTPException(403, "write access required")


def client_for_agent():
    app = FastAPI()
    app.include_router(agent_attachments.router(auth), prefix="/api")
    return TestClient(app)


URL = "/api/transactions/t-pepe-1/attachment"
AUTH = {"Authorization": "Bearer synthetic-test-writer"}


def test_attach_to_existing_transaction_and_retry(root):
    client = client_for_agent()
    before = details.get("t-pepe-1")
    for _ in range(2):
        response = client.post(URL, headers=AUTH, json={"pdf_base64": encode(PDF)})
        assert response.status_code == 200
        assert response.json() == {
            "id": "t-pepe-1",
            "documents": ["2026/receipts/2026-09-06_bar-pepe.pdf"],
        }
    assert (root / "docs" / response.json()["documents"][0]).read_bytes() == PDF
    assert details.get("t-pepe-1")["postings"] == before["postings"]
    assert len(list((root / "docs").rglob("*.pdf"))) == 1


def test_reject_unapproved_or_invalid_upload_without_writing(root):
    client = client_for_agent()
    body = {"pdf_base64": encode(PDF)}
    assert client.post(URL, json=body).status_code == 403
    assert client.post(URL, headers=AUTH, json={"pdf_base64": "??"}).status_code == 400
    assert client.post(URL, headers=AUTH, json={"pdf_base64": encode(b"html")}).status_code == 415
    assert client.post(URL, headers=AUTH, json={**body, "path": "x"}).status_code == 400
    unknown = URL.replace("t-pepe-1", "unknown")
    assert client.post(unknown, headers=AUTH, json=body).status_code == 404
    assert client.post(URL, headers=AUTH, json={
        "pdf_base64": encode(PDF + b"x" * agent_attachments.MAX_PDF_BYTES),
    }).status_code == 413
    assert details.get("t-pepe-1")["documents"] == []
    assert not list((root / "docs").rglob("*.pdf"))


def test_web_app_does_not_mount_agent_route(root):
    from fin.api import app

    client = TestClient(app)
    assert client.post(URL, json={"pdf_base64": encode(PDF)}).status_code == 422
    assert details.get("t-pepe-1")["documents"] == []
