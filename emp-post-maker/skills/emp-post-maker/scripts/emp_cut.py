"""Cuts one person out of a photo or a video frame, hair included, for the covers.

models/person.onnx is Google's MediaPipe selfie multiclass segmenter (Apache License 2.0), changed to ONNX with 16-bit weights.
It runs here with onnxruntime. Nothing is uploaded anywhere.
"""
import os
import numpy as np
from PIL import Image, ImageFilter

MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models', 'person.onnx')
_net = None


class CannotCut(Exception):
    """This picture, or this computer, cannot give a clean cutout. The message says why."""


def _look(im, box):
    """The model's view of one part of the picture: how sure it is of a person, and of hair, on a 256 grid."""
    q = np.asarray(im.crop(tuple(int(round(v)) for v in box)).resize((256, 256), Image.LANCZOS), np.float32)[None] / 255
    z = _net.run(None, {_net.get_inputs()[0].name: q})[0][0]; e = np.exp(z - z.max(-1, keepdims=True)); e /= e.sum(-1, keepdims=True)
    return np.dstack([1 - e[..., 0], e[..., 1]]).astype(np.float32)


def _grow(a, w, h):
    return np.dstack([np.asarray(Image.fromarray(a[..., k]).resize((w, h), Image.BICUBIC)) for k in (0, 1)])


def cut_out(im, face):
    """im: a picture. face: its one face in pixels, forehead to chin. Returns an RGBA picture at most 1080 wide, and its scale."""
    global _net
    if _net is None:
        try:
            import onnxruntime as ort
            o = ort.SessionOptions(); o.log_severity_level = 3; _net = ort.InferenceSession(MODEL, o, providers=['CPUExecutionProvider'])
        except Exception:
            raise CannotCut('People cannot be cut out here yet. Run pip install onnxruntime, then build the cover again.')
    im = im.convert('RGB'); W, H = im.size; x0, y0, x1, y1 = face[:4]; fh = y1 - y0; k = min(1, 1080 / W); w, h = round(W * k), round(H * k)
    A = _grow(_look(im, (0, 0, W, H)), w, h); s = 2.6 * fh; bx, by = (x0 + x1 - s) / 2, y0 - .95 * fh  # the whole picture, then a closer look at the head
    n = round(s * k); C = _grow(_look(im, (bx, by, bx + s, by + s)), n, n); X, Y = round(bx * k), round(by * k)
    yy, xx = np.mgrid[0:n, 0:n] / n; g = np.clip(np.minimum.reduce([xx, 1 - xx, 1 - yy]) * 8, 0, 1)[..., None]
    a, b, c, d = max(0, X), max(0, Y), min(w, X + n), min(h, Y + n); g, C = g[b - Y:d - Y, a - X:c - X], C[b - Y:d - Y, a - X:c - X]
    A[b:d, a:c] = A[b:d, a:c] * (1 - g) + C * g; hair = np.clip(A[..., 1] * 2, 0, 1); A = np.clip((A[..., 0] - .35) / .45, 0, 1)
    I = np.asarray(im.resize((w, h), Image.LANCZOS), np.float32); p = [int(v * k) for v in (x0, y0, x1, y1)]
    if A[p[1]:p[3], p[0]:p[2]].mean() < .85:
        raise CannotCut('The person could not be told apart from the background.')
    m = Image.fromarray((A * 255).astype(np.uint8)); r = max(1, round(w * .01))  # curls let the old background through, so its green comes out near the edge
    edge = 1 - np.asarray(m.filter(ImageFilter.MinFilter(2 * r + 1)).filter(ImageFilter.GaussianBlur(r)), np.float32) / 255
    G = I.copy(); G[..., 1] = np.minimum(I[..., 1], (I[..., 0] + I[..., 2]) / 2); t = (edge * hair)[..., None]; I = I * (1 - t) + G * .94 * t
    return Image.fromarray(np.dstack([I, A * 255]).clip(0, 255).astype(np.uint8), 'RGBA'), k
