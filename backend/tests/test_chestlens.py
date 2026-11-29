from io import BytesIO
from pathlib import Path
import torch
from PIL import Image
from app.ml.model import build_classifier, model_service


def make_png_bytes(width: int = 64, height: int = 64, color: tuple[int, int, int] = (120, 120, 120)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="PNG")
    return buf.getvalue()


def make_jpeg_bytes(width: int = 64, height: int = 64) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(80, 90, 100)).save(buf, format="JPEG")
    return buf.getvalue()


def register_and_login(tc, email: str, password: str = "ResearchPass123!", name: str = "Test Researcher") -> str:
    resp = tc.post("/api/auth/register", json={"email": email, "full_name": name, "password": password})
    assert resp.status_code == 201, resp.text
    return resp.json()["access_token"]


def login_admin(tc) -> str:
    resp = tc.post("/api/auth/login", json={"email": "admin@chestlens.test", "password": "AdminPass123!"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_unauthenticated_routes_blocked(client):
    tc, _ = client
    assert tc.get("/api/submissions").status_code == 401
    assert tc.get("/api/model/status").status_code == 401
    assert tc.get("/api/admin/submissions").status_code == 401


def test_batch_upload_20_images_and_persistence(client):
    tc, storage_dir = client
    token = register_and_login(tc, "alice@chestlens.test")
    headers = {"Authorization": f"Bearer {token}"}

    png = make_png_bytes()
    files = [("files", (f"xray_{i}.png", png, "image/png")) for i in range(20)]
    resp = tc.post(
        "/api/submissions",
        headers=headers,
        files=files,
        data={"consent_given": "true", "submitter_note": "Batch 20"},
    )
    assert resp.status_code == 201, resp.text
    items = resp.json()
    assert len(items) == 20

    # Verify persistence on subsequent listing (survives reload)
    list_resp = tc.get("/api/submissions", headers=headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 20

    # 21 images in a single batch must be rejected
    files_21 = [("files", (f"xray_{i}.png", png, "image/png")) for i in range(21)]
    resp_21 = tc.post(
        "/api/submissions",
        headers=headers,
        files=files_21,
        data={"consent_given": "true"},
    )
    assert resp_21.status_code == 400


def test_upload_validation_and_consent(client):
    tc, _ = client
    token = register_and_login(tc, "validator@chestlens.test")
    headers = {"Authorization": f"Bearer {token}"}

    # Missing consent
    resp_no_consent = tc.post(
        "/api/submissions",
        headers=headers,
        files=[("files", ("xray.png", make_png_bytes(), "image/png"))],
        data={"consent_given": "false"},
    )
    assert resp_no_consent.status_code == 400

    # Spoofed non-image file with .jpg extension
    resp_bad_img = tc.post(
        "/api/submissions",
        headers=headers,
        files=[("files", ("fake.jpg", b"not-a-real-jpeg", "image/jpeg"))],
        data={"consent_given": "true"},
    )
    assert resp_bad_img.status_code == 400

    # Oversized (> 10 MB)
    oversized = b"x" * (10 * 1024 * 1024 + 10)
    resp_big = tc.post(
        "/api/submissions",
        headers=headers,
        files=[("files", ("huge.png", oversized, "image/png"))],
        data={"consent_given": "true"},
    )
    assert resp_big.status_code == 413


def test_access_control_and_admin_inbox(client):
    tc, _ = client
    alice_token = register_and_login(tc, "alice2@chestlens.test")
    bob_token = register_and_login(tc, "bob@chestlens.test")
    admin_token = login_admin(tc)

    alice_hdr = {"Authorization": f"Bearer {alice_token}"}
    bob_hdr = {"Authorization": f"Bearer {bob_token}"}
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}

    up = tc.post(
        "/api/submissions",
        headers=alice_hdr,
        files=[("files", ("alice_xray.jpg", make_jpeg_bytes(), "image/jpeg"))],
        data={"consent_given": "true", "submitter_note": "Alice study"},
    )
    assert up.status_code == 201
    sub_id = up.json()[0]["id"]

    # Bob cannot access Alice's metadata, image, predict, or delete
    assert tc.get(f"/api/submissions/{sub_id}", headers=bob_hdr).status_code == 403
    assert tc.get(f"/api/submissions/{sub_id}/image", headers=bob_hdr).status_code == 403
    assert tc.post(f"/api/submissions/{sub_id}/predict", headers=bob_hdr, json={"threshold": 0.5}).status_code == 403
    assert tc.delete(f"/api/submissions/{sub_id}", headers=bob_hdr).status_code == 403

    # Ordinary user cannot access admin inbox
    assert tc.get("/api/admin/submissions", headers=bob_hdr).status_code == 403

    # Admin can access consented submission in admin inbox and view image
    inbox = tc.get("/api/admin/submissions", headers=admin_hdr)
    assert inbox.status_code == 200
    assert any(item["id"] == sub_id for item in inbox.json())
    assert tc.get(f"/api/submissions/{sub_id}/image", headers=admin_hdr).status_code == 200


def test_deletion_removes_image_and_record(client):
    tc, storage_dir = client
    token = register_and_login(tc, "del@chestlens.test")
    headers = {"Authorization": f"Bearer {token}"}

    up = tc.post(
        "/api/submissions",
        headers=headers,
        files=[("files", ("to_delete.png", make_png_bytes(), "image/png"))],
        data={"consent_given": "true"},
    )
    assert up.status_code == 201
    sub_id = up.json()[0]["id"]

    # Confirm file exists in storage
    stored_files = list(storage_dir.rglob("*"))
    assert any(p.is_file() for p in stored_files)

    # Delete submission
    del_resp = tc.delete(f"/api/submissions/{sub_id}", headers=headers)
    assert del_resp.status_code == 204

    # Both record and object must be gone
    assert tc.get(f"/api/submissions/{sub_id}", headers=headers).status_code == 404
    assert tc.get(f"/api/submissions/{sub_id}/image", headers=headers).status_code == 404
    remaining_files = [p for p in storage_dir.rglob("*") if p.is_file()]
    assert len(remaining_files) == 0


def test_model_not_configured_and_real_checkpoint_inference(client, tmp_path: Path):
    tc, _ = client
    token = register_and_login(tc, "ml@chestlens.test")
    headers = {"Authorization": f"Bearer {token}"}

    # Unconfigured by default -> must not fake scores
    status_resp = tc.get("/api/model/status", headers=headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["configured"] is False

    up = tc.post(
        "/api/submissions",
        headers=headers,
        files=[("files", ("scan.png", make_png_bytes(128, 128), "image/png"))],
        data={"consent_given": "true"},
    )
    sub_id = up.json()[0]["id"]

    pred_unconf = tc.post(f"/api/submissions/{sub_id}/predict", headers=headers, json={"threshold": 0.5})
    assert pred_unconf.status_code == 503
    assert "Model not configured" in pred_unconf.json()["detail"]

    # Now create a real PyTorch checkpoint and load it
    ckpt_path = tmp_path / "test_resnet18.pt"
    net = build_classifier("resnet18")
    torch.save(
        {
            "architecture": "resnet18",
            "model_version": "resnet18-test-v1",
            "state_dict": net.state_dict(),
        },
        ckpt_path,
    )

    import os
    from app.config import get_settings

    os.environ["MODEL_CHECKPOINT_PATH"] = str(ckpt_path)
    get_settings.cache_clear()
    model_service.load_from_settings()
    assert model_service.configured is True

    pred_ok = tc.post(f"/api/submissions/{sub_id}/predict", headers=headers, json={"threshold": 0.5})
    assert pred_ok.status_code == 200, pred_ok.text
    data = pred_ok.json()
    assert data["status"] == "done"
    assert 0.0 <= data["pneumonia_probability"] <= 1.0
    assert data["predicted_class"] in {"NORMAL", "PNEUMONIA"}
    assert data["model_version"] == "resnet18-test-v1"
