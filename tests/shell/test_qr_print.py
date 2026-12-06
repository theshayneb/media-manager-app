from datetime import datetime
from pathlib import Path

from PIL import Image

from media_manager import qr_print
from media_manager.print_size import BORDER


def test_square_600_dpi_with_the_print_border(tmp_path):
    link = "https://1drv.ms/v/c/0123456789abcdef/EXAMPLEexampleEXAMPLEexample_123456?e=AbCdEf"
    img = qr_print.qr_image(link)
    assert img.size == (1200, 1200)
    # the border is white all round, and the code is inside it
    assert all(img.getpixel((x, y)) == (255, 255, 255) for x in range(0, 1200, 7) for y in range(BORDER))
    assert min(img.convert("L").crop((BORDER, BORDER, 1200 - BORDER, 1200 - BORDER)).getdata()) == 0
    out = qr_print.save_qr(str(tmp_path / "Trip clip.mp4"), link, str(tmp_path / "prints"),
                           datetime(2026, 11, 21, 14, 53))
    assert Path(out).name == "Trip clip - QR 2x2.jpg"
    with Image.open(out) as saved:
        assert saved.size == (1200, 1200) and round(saved.info["dpi"][0]) == 600
        assert saved.getexif().get_ifd(0x8769)[0x9003] == "2026:11:21 14:53:00"


def test_reads_back(tmp_path):
    """The code really holds the link (decoded with OpenCV's QR reader)."""
    import cv2
    import numpy as np

    link = "https://1drv.ms/v/c/abc/XYZ"
    img = np.array(qr_print.qr_image(link).convert("RGB"))
    text, _pts, _ = cv2.QRCodeDetector().detectAndDecode(img)
    assert text == link


def test_onedrive_path(tmp_path):
    root = tmp_path / "OneDrive"
    assert qr_print.onedrive_path(str(root / "Pictures" / "2026" / "a.mp4"), root) == "Pictures/2026/a.mp4"
    assert qr_print.onedrive_path(str(tmp_path / "elsewhere" / "a.mp4"), root) is None
    assert qr_print.onedrive_path("x.mp4", None) is None


def test_share_link_and_sign_in_kept(tmp_path, monkeypatch):
    from media_manager import onedrive

    d = onedrive.OneDrive(tmp_path)
    assert not d.signed_in
    d._store({"access_token": "a", "refresh_token": "r", "expires_in": 3600})
    again = onedrive.OneDrive(tmp_path)
    assert again.signed_in
    calls = []

    def request(method, url, body=None):
        calls.append((method, url, body))
        return {"id": "ITEM"} if method == "GET" else {"link": {"webUrl": "https://1drv.ms/v/c/x/Y"}}

    monkeypatch.setattr(again, "_request", request)
    assert again.share_link("Pictures/2026/Trip #1/clip.mp4") == "https://1drv.ms/v/c/x/Y"
    assert calls[0][1].endswith("/me/drive/root:/Pictures/2026/Trip%20%231/clip.mp4?select=id,name")
    assert calls[1] == ("POST", onedrive.GRAPH + "/me/drive/items/ITEM/createLink",
                        {"type": "view", "scope": "anonymous"})
    again.sign_out()
    assert not onedrive.OneDrive(tmp_path).signed_in


def test_menu_offers_it_for_one_video_only(tmp_path):
    from media_manager.bars import _is_video

    assert _is_video("a.mp4") and not _is_video("a.jpg")
