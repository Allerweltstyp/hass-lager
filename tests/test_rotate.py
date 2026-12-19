import io

from PIL import Image

from app import db


def _jpeg(w=400, h=200):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (200, 30, 30)).save(buf, "JPEG")
    return buf.getvalue()


def test_rotate_photo(client):
    item = client.post("/api/items", json={"name": "Lampe"}).json()
    client.post(f"/api/items/{item['id']}/photos", files={"file": ("a.jpg", _jpeg(), "image/jpeg")})
    photo = client.get(f"/api/items/{item['id']}").json()["photos"][0]
    old_files = set(db.PHOTO_DIR.iterdir())
    r = client.post(f"/api/photos/{photo['id']}/rotate", json={"degrees": 90}).json()
    assert r["v"] != photo["v"]
    img = Image.open(io.BytesIO(client.get(f"/api/photos/{photo['id']}?v={r['v']}").content))
    assert img.size == (200, 400)
    thumb = Image.open(io.BytesIO(client.get(f"/api/photos/{photo['id']}?thumb=true").content))
    assert thumb.size[1] > thumb.size[0]
    assert not (old_files & set(db.PHOTO_DIR.iterdir()))  # alte Dateien entfernt
    # Listen bekommen die neue Kennung, damit der Browser das neue Bild lädt
    assert client.get(f"/api/items/{item['id']}").json()["photos"][0]["v"] == r["v"]
    assert client.get("/api/items").json()["items"][0]["photo_v"] == r["v"]
    client.post(f"/api/photos/{photo['id']}/rotate", json={"degrees": 180})
    assert client.post(f"/api/photos/{photo['id']}/rotate", json={"degrees": 45}).status_code == 422
    assert client.post("/api/photos/999/rotate", json={"degrees": 90}).status_code == 404
