"""حسابات مكان الصورة داخل إطار القص (بدون Qt، عشان تنجرّب لحالها)."""


def cover_geometry(img_w, img_h, frame_w, frame_h, zoom, off_x, off_y):
    """مكان الصورة داخل الإطار بحيث الإطار يضل مغطّى بالكامل.
    zoom=1 يعني الصورة تغطي الإطار بالضبط، وأكبر يعني تكبير.
    بترجع (x, y, w, h, off_x, off_y) نسبةً لزاوية الإطار، والإزاحة بعد ضبطها."""
    base = max(frame_w / img_w, frame_h / img_h)
    s = base * max(1.0, zoom)
    w, h = img_w * s, img_h * s
    max_x, max_y = (w - frame_w) / 2, (h - frame_h) / 2
    off_x = max(-max_x, min(max_x, off_x))
    off_y = max(-max_y, min(max_y, off_y))
    return (frame_w - w) / 2 + off_x, (frame_h - h) / 2 + off_y, w, h, off_x, off_y
